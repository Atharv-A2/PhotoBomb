import os
import time
from pathlib import Path

from app.core.config.settings import (
    get_settings,
)

settings = get_settings()


def media_cache_root() -> Path:
    root = (
        settings.temp_storage_path.parent
        / "cache"
    )

    root.mkdir(
        parents=True,
        exist_ok=True,
    )

    return root


def media_cache_path(
    storage_key: str,
    extension: str,
) -> Path:

    filename = (
        storage_key.replace(
            ":",
            "_",
        )
        + extension
    )

    return (
        media_cache_root()
        / filename
    )


def mark_cache_used(
    path: Path,
) -> None:
    """
    Record a cache hit for LRU ordering.

    Only the access time changes. The modified time feeds
    the HTTP ETag, so changing it would make clients
    download the image again.
    """

    try:
        os.utime(
            path,
            (
                time.time(),
                path.stat().st_mtime,
            ),
        )
    except OSError:
        pass


def prune_image_cache() -> None:
    """
    Delete the least recently used images until the cache
    is below IMAGE_CACHE_LIMIT_GB.

    Only files directly inside the cache folder are touched.
    The video cache lives in subfolders and has its own limit.
    """

    limit = settings.IMAGE_CACHE_LIMIT_GB * 1024**3

    entries = []
    total = 0

    for file in media_cache_root().iterdir():

        try:
            # .tmp files are downloads still in progress
            if (
                not file.is_file()
                or file.suffix == ".tmp"
            ):
                continue

            stat = file.stat()

        except OSError:
            continue

        entries.append(
            (
                max(stat.st_atime, stat.st_mtime),
                stat.st_size,
                file,
            )
        )
        total += stat.st_size

    entries.sort(
        key=lambda entry: entry[0]
    )

    for _, size, file in entries:

        if total <= limit:
            break

        try:
            file.unlink()
        except OSError:
            # In use, or already removed by another process
            continue

        total -= size