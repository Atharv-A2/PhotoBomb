from fastapi import Response
from pathlib import Path
from fastapi import HTTPException
from fastapi import Request
from fastapi.responses import FileResponse

from app.core.config.settings import (
    get_settings,
)

from app.db.repositories.media_repository import (
    MediaRepository,
)

from app.db.repositories.media_storage_repository import (
    MediaStorageRepository,
)

from app.schemas.media.viewer import (
    ViewerResponse,
)
from app.schemas.media.status import (
    MediaStatusResponse,
)
from app.schemas.media.detail import (
    MediaDetailResponse,
)
from app.db.repositories.media_thumbnail_repository import (
    MediaThumbnailRepository,
)
from app.services.storage.storage_service import (
    StorageService,
)
from app.providers.telegram.models import (
    TelegramRange,
)

from app.services.cache.media_cache_manager import (
    get_media_cache_manager
)
from app.db.enums.media_status import (
    MediaStatus,
)
from app.services.media.upload_progress import (
    get_upload_progress,
)
from app.services.streaming.closing_response import (
    ClosingStreamingResponse,
)

settings = get_settings()


class ViewerService:

    def __init__(
        self,
        session,
    ):
        self.media = (
            MediaRepository(
                session
            )
        )

        self.storage = (
            MediaStorageRepository(
                session
            )
        )
        
        self.thumbnail_repo = (
            MediaThumbnailRepository(
                session
            )
        )

        self.storage_service = StorageService()

        self.cache = get_media_cache_manager()


    async def _get_owned_media(
        self,
        media_id,
        user_id,
    ):
        # Someone else's media looks the same as missing media,
        # so the response never reveals that it exists.
        media = await self.media.get_for_user(
            media_id,
            user_id,
        )

        if media is None:
            raise HTTPException(
                status_code=404,
                detail="Media not found",
            )

        return media


    async def get_detail(
        self,
        media_id,
        user_id,
    ):
        media = await self._get_owned_media(
            media_id,
            user_id,
        )

        return (
            MediaDetailResponse(
                id=media.id,
                media_type=
                    media.media_type,
                original_filename=
                    media.original_filename,
                file_size=
                    media.file_size,
                width=
                    media.width,
                height=
                    media.height,
                duration=
                    media.duration,
                capture_time=
                    media.capture_time,
            )
        )

    async def get_viewer(
        self,
        media_id,
        user_id,
    ):
        await self._get_owned_media(
            media_id,
            user_id,
        )

        storage = (
            await self.storage
            .get_by_media_id(
                media_id
            )
        )

        if storage is None:
            raise ValueError(
                "Storage not found"
            )

        file_id = (
            storage
            .storage_metadata[
                "file_id"
            ]
        )

        telegram_file = (
            self.telegram
            .get_file(
                file_id
            )
        )

        download_url = (
            self.telegram
            .build_download_url(
                telegram_file[
                    "file_path"
                ]
            )
        )

        return ViewerResponse(
            download_url=
                download_url
        )
    

    async def stream_media(
        self,
        media_id,
        user_id,
        request: Request,
    ):
        media = await self._get_owned_media(
            media_id,
            user_id,
        )

        storage = await self.storage.get_by_media_id(
            media_id
        )

        if storage is None:
            raise ValueError(
                "Storage not found"
            )

        ####################################################################
        # IMAGE
        #
        # Cache locally
        ####################################################################

        if media.media_type.value == "IMAGE":

            extension = Path(
                media.original_filename
            ).suffix

            cached_path = await self.cache.get_ensure_cached_path(
                storage.storage_key,
                extension,
                storage.storage_metadata
            )

            return FileResponse(

                cached_path,

                media_type=media.mime_type,
            )

        ####################################################################
        # VIDEO
        #
        # Direct Telegram Streaming
        ####################################################################

        file_size = int(
            storage.storage_metadata[
                "file_size"
            ]
        )

        range_header = request.headers.get(
            "range"
        )

        byte_range = TelegramRange.from_header(

            range_header,

            file_size,
        )

        headers = {

            "Accept-Ranges": "bytes",

            "Content-Length": str(
                byte_range.length
            ),

            "Content-Range":

                (
                    f"bytes "
                    f"{byte_range.start}-"
                    f"{byte_range.end}/"
                    f"{file_size}"
                ),

            "Cache-Control":
                "private, max-age=0",

            "Content-Length":
                str(byte_range.length),

            "ETag": storage.storage_key,
        }

        return ClosingStreamingResponse(

            self.cache.stream(

                storage_key=storage.storage_key,

                storage_metadata=storage.storage_metadata,

                byte_range=byte_range,
            ),

            status_code=206,

            media_type=media.mime_type,

            headers=headers,
        )
    
    

    async def get_thumbnail(
        self,
        thumbnail_id,
        user_id,
    ):
        thumbnail = await (
            self.thumbnail_repo.get_for_user(
                thumbnail_id,
                user_id,
            )
        )

        if thumbnail is None:
            raise HTTPException(
                status_code=404,
                detail="Thumbnail not found",
            )
        
        path = Path(
            thumbnail.path
        )

        if not path.exists():
            raise HTTPException(
                status_code=404,
                detail="Thumbnail not found"
            )

        return FileResponse(
            path,
            media_type="image/webp",
        )
    

    async def get_status(
        self,
        media_id,
        user_id,
    ):
        media = await self._get_owned_media(
            media_id,
            user_id,
        )

        progress = None

        if media.status == MediaStatus.UPLOADING_TELEGRAM:
            progress = await get_upload_progress(
                media.id
            )

        return MediaStatusResponse(

            media_id=str(media.id),

            status=media.status.value,

            progress=progress,
        )