import logging
from functools import partial
from pathlib import Path

from app.db.repositories.media_repository import (
    MediaRepository,
)
from app.db.session.session import (
    AsyncSessionLocal,
)
from app.db.session.worker_session import (
    WorkerSessionLocal,
)
from app.services.metadata.metadata_service import (
    MetadataService,
)
from app.workers.celery.app import (
    celery_app,
)
from app.db.enums.thumbnail_type import (
    ThumbnailType,
)
from app.db.models.media_thumbnail import (
    MediaThumbnail,
)
from app.services.thumbnails.thumbnail_service import (
    ThumbnailService,
)
from app.db.repositories.Sync.worker_media_repository import (
    WorkerMediaRepository,
)
from app.db.repositories.Sync.worker_media_thumbnail_repository import (
    WorkerMediaThumbnailRepository,
)
from app.db.enums.media_status import (
    MediaStatus,
)
from app.services.storage.factory import (
    StorageProviderFactory,
)
from app.db.enums.storage_provider_type import (
    StorageProviderType,
)
from app.db.repositories.Sync.worker_media_storage_repository import (
    WorkerMediaStorageRepository,
)
from app.db.models.media_storage import (
    MediaStorage,
)
from app.db.repositories.Sync.worker_storage_provider_repository import (
    WorkerStorageProviderRepository,
)
from app.db.repositories.Sync.worker_upload_session_repository import (
    WorkerUploadSessionRepository,
)

from app.core.config.settings import (
    get_settings,
)
from app.db.enums.media_type import (
    MediaType,
)
from app.providers.telegram.lifecycle import (
    TelegramLifecycle,
)
from app.services.cache.cache_utils import (
    media_cache_path,
    prune_image_cache,
)
from app.services.cache.media_cache_manager import (
    CacheFilesystem,
)
from app.services.media.upload_progress import (
    clear_upload_progress,
    save_upload_progress,
)
from app.utils.file_utils import (
    move_file,
)

logger = logging.getLogger(
    __name__
)
settings = get_settings()


@celery_app.task(
    name="media.process",
)
def process_media(
    media_id: str,
    upload_session_id,
):
    process_media_sync(
        media_id,
        upload_session_id,
    )


def process_media_sync(
    media_id: str,
    upload_session_id,
):
    with (
        WorkerSessionLocal()
        as session
    ):
        try:
            repo = (
                WorkerMediaRepository(
                    session
                )
            )

            upload_repo = (
                WorkerUploadSessionRepository(
                    session
                )
            )

            media = (
                repo.get(
                    media_id
                )
            )

            if media is None:
                logger.error(
                    "Media not found %s",
                    media_id,
                )
                return

            metadata_service = (
                MetadataService()
            )

            metadata = (
                metadata_service.extract(
                    media.media_type,
                    Path(
                        media.temp_path
                    ),
                )
            )

            
            repo.update_metadata(
                media,
                metadata,
            )
            

            thumbnail_service = (
                ThumbnailService()
            )

            root = (
                settings.thumbnail_storage_path
                / (
                    "images"
                    if media.media_type.value
                    == "IMAGE"
                    else "videos"
                )
            )

            thumbnail_path = (
                thumbnail_service.generate(
                    media.media_type,
                    Path(media.temp_path),
                    root,
                )
            )

            repo_thumbnail = (
                WorkerMediaThumbnailRepository(
                    session
                )
            )

            thumbnail = MediaThumbnail(
                media_id=media.id,
                thumbnail_type=(
                    ThumbnailType.IMAGE
                    if media.media_type.value
                    == "IMAGE"
                    else ThumbnailType.VIDEO_PREVIEW
                ),
                path=str(
                    thumbnail_path
                ),
                width=min(
                    media.width or 512,
                    512,
                ),
                height=min(
                    media.height or 512,
                    512,
                ),
                size_bytes=(
                    thumbnail_path.stat()
                    .st_size
                ),
            )

            repo_thumbnail.create(
                thumbnail
            )

            repo.update_status(
                media,
                MediaStatus
                .UPLOADING_TELEGRAM,
            )

            provider_repo = (
                WorkerStorageProviderRepository(
                    session
                )
            )

            provider = (
                provider_repo.get_active(
                    StorageProviderType
                    .TELEGRAM
                )
            )

            if provider is None:
                raise RuntimeError(
                    "Telegram provider "
                    "not configured"
                )
            
            storage_provider = (
                StorageProviderFactory.get(
                    provider.type
                )
            )

            #
            # Celery's thread pool never fires
            # worker_process_init, so connect here.
            # Does nothing if already connected.
            #
            TelegramLifecycle.instance().start()

            #
            # Commit now so the app can see that the Telegram
            # upload has started.
            #
            session.commit()

            logger.info(
                "Uploading media %s to %s",
                media.id,
                provider.type.value,
            )

            upload_result = (
                storage_provider
                .upload_file(
                    Path(
                        media.temp_path
                    ),
                    media.media_type,
                    progress_callback=partial(
                        save_upload_progress,
                        media.id,
                    ),
                )
            )

            logger.info(
                "Upload complete %s",
                upload_result.storage_key,
            )

            repo_storage = (
                WorkerMediaStorageRepository(
                    session
                )
            )

            storage = MediaStorage(
                media_id=media.id,
                storage_provider_id=
                    provider.id,
                storage_key=
                    upload_result
                    .storage_key,
                storage_metadata=
                    upload_result
                    .metadata,
            )

            repo_storage.create(
                storage
            )

            temp_path = Path(
                media.temp_path
            )

            try:
                if media.media_type == MediaType.IMAGE:
                    #
                    # Keep the original as the cached copy, so
                    # the first view needs no Telegram download.
                    # The path must match ViewerService.
                    #
                    move_file(
                        temp_path,
                        media_cache_path(
                            upload_result.storage_key,
                            Path(
                                media.original_filename
                            ).suffix,
                        ),
                    )
                    prune_image_cache()

                elif (
                    media.file_size
                    <= settings.VIDEO_CACHE_LIMIT_GB
                    * 1024**3
                ):
                    #
                    # Same for videos, so the first play is
                    # served from disk.
                    #
                    CacheFilesystem().store(
                        temp_path,
                        upload_result.storage_key,
                    )

                elif temp_path.exists():
                    temp_path.unlink()

            except Exception:
                logger.warning(
                    "Unable to cache or delete temp file %s",
                    temp_path,
                    exc_info=True,
                )

            upload_session = (
                upload_repo
                .get(
                    upload_session_id
                )
            )

            if upload_session:
                upload_repo.delete(
                    upload_session
                )

            repo.update_status(
                media,
                MediaStatus
                .AVAILABLE,
            )

            session.commit()

            logger.info(
                "Metadata extracted for %s",
                media_id,
            )

        except Exception as exc:

            logger.exception(
                "Media processing failed. "
                "media=%s "
                "session=%s",
                media_id,
                upload_session_id,
            )

            session.rollback()

            failed_media = repo.get(
                media_id
            )

            if failed_media:
                repo.update_status(
                    failed_media,
                    MediaStatus.FAILED,
                )

                session.commit()

            raise

        finally:
            clear_upload_progress(
                media_id
            )