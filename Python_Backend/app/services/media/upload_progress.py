"""
Telegram upload progress, shared between Celery and the API.

Celery writes the percentage to Redis and the status endpoint
reads it. Progress is only for display, so a Redis problem must
never fail an upload or a status request.
"""

import logging
from functools import lru_cache

import redis
import redis.asyncio as async_redis

from app.core.config.settings import (
    get_settings,
)

logger = logging.getLogger(__name__)

settings = get_settings()

# Removes leftovers if a worker dies during an upload
TTL_SECONDS = 3600

TIMEOUT_SECONDS = 1


def _key(
    media_id,
) -> str:
    return f"photobomb:upload-progress:{media_id}"


@lru_cache(maxsize=None)
def _sync_client() -> redis.Redis:
    return redis.Redis.from_url(
        settings.redis_url,
        socket_timeout=TIMEOUT_SECONDS,
        socket_connect_timeout=TIMEOUT_SECONDS,
    )


@lru_cache(maxsize=None)
def _async_client() -> async_redis.Redis:
    return async_redis.Redis.from_url(
        settings.redis_url,
        socket_timeout=TIMEOUT_SECONDS,
        socket_connect_timeout=TIMEOUT_SECONDS,
    )


def save_upload_progress(
    media_id,
    sent_bytes: int,
    total_bytes: int,
) -> None:
    percent = (
        min(100, sent_bytes * 100 // total_bytes)
        if total_bytes
        else 0
    )

    try:
        _sync_client().set(
            _key(media_id),
            percent,
            ex=TTL_SECONDS,
        )
    except redis.RedisError:
        logger.warning(
            "Unable to save upload progress for %s",
            media_id,
        )


def clear_upload_progress(
    media_id,
) -> None:
    try:
        _sync_client().delete(
            _key(media_id)
        )
    except redis.RedisError:
        pass


async def get_upload_progress(
    media_id,
) -> int:
    try:
        value = await _async_client().get(
            _key(media_id)
        )
    except redis.RedisError:
        return 0

    return int(value or 0)
