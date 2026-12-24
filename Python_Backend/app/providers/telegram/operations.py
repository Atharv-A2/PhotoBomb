from __future__ import annotations

import asyncio
import contextlib
import logging

from collections import deque
from pathlib import Path
from typing import AsyncGenerator, Callable, Iterator

from telethon import utils
from telethon.errors import (
    AuthKeyError,
    FilerefUpgradeNeededError,
    FileReferenceExpiredError,
    FloodWaitError,
    RPCError,
)
from telethon.tl.custom import Message
from telethon.tl.types import Document

from app.providers.telegram.exceptions import (
    TelegramAuthenticationError,
    TelegramConnectionError,
    TelegramDownloadError,
    TelegramMediaNotFoundError,
    TelegramTransportError,
    TelegramUploadError,
)

from app.providers.telegram.models import (
    TelegramMedia,
    TelegramRange,
)

from app.providers.telegram.worker import (
    TelegramWorker,
)

logger = logging.getLogger(__name__)

# Telethon logs a line for every part it downloads
logging.getLogger(
    "telethon.client.downloads"
).setLevel(logging.WARNING)


KB = 1024


def plan_parts(
    start: int,
    end: int,
    min_size: int,
    max_size: int,
) -> Iterator[tuple[int, int]]:
    """
    Split the inclusive byte range into (offset, size) requests.

    Telegram needs each offset to be a multiple of its size, and
    a request must not cross a 1 MB boundary. Sizes start small,
    so the first bytes arrive quickly, then grow to max_size.
    """

    offset = start - start % min_size

    while offset <= end:

        # Largest power of two that divides the offset
        size = min(
            max_size,
            (offset & -offset) or min_size,
        )

        # Don't fetch far past the end of the range
        while (
            size > min_size
            and offset + size // 2 > end
        ):
            size //= 2

        yield offset, size

        offset += size


class TelegramOperations:

    # Telegram's maximum. Each part waits for a reply, so
    # larger parts mean fewer round trips.
    UPLOAD_PART_SIZE_KB = 512

    MIN_DOWNLOAD_PART = 128 * KB

    MAX_DOWNLOAD_PART = 1024 * KB

    # Parts requested at once. Higher is faster, but more
    # likely to hit Telegram's rate limits.
    STREAM_PARALLEL_PARTS = 4

    # Lower, because it often runs next to a live stream
    DOWNLOAD_PARALLEL_PARTS = 2

    def __init__(
        self,
        worker: TelegramWorker,
    ):

        self._worker = worker


    def _map_exception(
        self,
        exc: Exception,
    ) -> Exception:

        if isinstance(
            exc,
            AuthKeyError,
        ):
            return TelegramAuthenticationError(
                "Telegram authentication failed.",
                cause=exc,
            )

        if isinstance(
            exc,
            FloodWaitError,
        ):
            return TelegramTransportError(
                f"Flood wait: {exc.seconds}s",
                cause=exc,
            )

        if isinstance(
            exc,
            RPCError,
        ):
            return TelegramConnectionError(
                str(exc),
                cause=exc,
            )

        return TelegramTransportError(
            str(exc),
            cause=exc,
        )
    

    async def _resolve_message(
        self,
        media: TelegramMedia,
    ) -> Message:

        message = await (
            self._worker.get_cached_message(
                media.chat_id,
                media.message_id,
            )
        )

        if message is not None:
            return message

        entity = await (
            self._worker.get_entity(
                media.chat_id,
            )
        )

        message = await (
            self._worker.client.get_messages(
                entity,
                ids=media.message_id,
            )
        )

        if message is None:

            raise TelegramMediaNotFoundError(
                f"Telegram message "
                f"{media.message_id} "
                f"not found."
            )

        await self._worker.cache_message(
            message
        )

        return message
    

    async def _read_part(
        self,
        media: TelegramMedia,
        offset: int,
        size: int,
    ) -> bytes:

        for attempt in range(2):

            message = await self._resolve_message(
                media
            )

            request = self._worker.client.iter_download(
                message.media,
                offset=offset,
                request_size=size,
                limit=1,
            )

            try:

                data = b""

                async for chunk in request:
                    data = bytes(chunk)

                expected = min(
                    size,
                    media.file_size - offset,
                )

                if len(data) != expected:

                    raise TelegramDownloadError(
                        f"Incomplete part at {offset}: "
                        f"{len(data)}/{expected}"
                    )

                return data

            except (
                FileReferenceExpiredError,
                FilerefUpgradeNeededError,
            ):

                if attempt:
                    raise

                #
                # File links expire. Fetch the message again
                # to get a new one.
                #
                self._worker.invalidate_message(
                    media.chat_id,
                    media.message_id,
                )

            finally:

                # Raises AttributeError if it never started
                with contextlib.suppress(AttributeError):
                    await request.close()


    async def _read_range(
        self,
        media: TelegramMedia,
        start: int,
        end: int,
        parallel: int,
    ) -> AsyncGenerator[
        bytes,
        None,
    ]:
        """
        Yield the inclusive byte range in order, while
        downloading up to `parallel` parts at once.

        Nothing more is requested until the caller reads,
        so memory stays below `parallel` parts.
        """

        # Fetch and cache it once, before the parts need it
        await self._resolve_message(media)

        parts = plan_parts(
            start,
            end,
            self.MIN_DOWNLOAD_PART,
            self.MAX_DOWNLOAD_PART,
        )

        pending: deque[
            tuple[int, asyncio.Task]
        ] = deque()

        def fill():

            while len(pending) < parallel:

                part = next(parts, None)

                if part is None:
                    return

                offset, size = part

                pending.append(
                    (
                        offset,
                        asyncio.create_task(
                            self._read_part(
                                media,
                                offset,
                                size,
                            )
                        ),
                    )
                )

        try:

            fill()

            while pending:

                offset, task = pending[0]

                data = await task

                pending.popleft()

                fill()

                yield data[
                    max(start - offset, 0):
                    end - offset + 1
                ]

        finally:

            tasks = [
                task
                for _, task in pending
            ]

            for task in tasks:
                task.cancel()

            await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )


    async def send_to_saved_messages(
        self,
        text: str,
    ) -> None:

        await self._worker.ensure_connected()

        try:

            await self._worker.client.send_message(
                "me",
                text,
            )

        except Exception as exc:

            raise self._map_exception(
                exc
            ) from exc


    async def upload_document(
        self,
        chat_id: int,
        path: Path,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> TelegramMedia:

        await self._worker.ensure_connected()

        try:

            entity = await (
                self._worker.get_entity(
                    chat_id,
                )
            )

            #
            # send_file() cannot set the part size, so upload
            # the file first and then send it.
            #
            uploaded_file = await (
                self._worker.client.upload_file(
                    str(path),
                    part_size_kb=self.UPLOAD_PART_SIZE_KB,
                    progress_callback=progress_callback,
                )
            )

            #
            # Read these from the path, because the uploaded
            # handle does not carry them reliably.
            #
            attributes, mime_type = (
                utils.get_attributes(
                    str(path),
                    force_document=True,
                )
            )

            message = await (
                self._worker.client.send_file(
                    entity,
                    file=uploaded_file,
                    attributes=attributes,
                    mime_type=mime_type,
                    force_document=True,
                )
            )

            await self._worker.cache_message(
                message
            )

            document: Document | None = (
                message.document
            )

            if document is None:

                raise TelegramUploadError(
                    "Uploaded message "
                    "contains no document."
                )

            return TelegramMedia(

                chat_id=int(message.chat_id),

                message_id=int(message.id),

                file_size=document.size,

                mime_type=document.mime_type,

                filename=(
                    document.attributes[0].file_name
                    if (
                        document.attributes
                        and hasattr(
                            document.attributes[0],
                            "file_name",
                        )
                    )
                    else path.name
                ),
            )

        except Exception as exc:

            raise self._map_exception(
                exc
            ) from exc
        

    async def download_to_path(
        self,
        media: TelegramMedia,
        destination: Path,
    ) -> Path:

        await self._worker.ensure_connected()

        try:

            message = await self._resolve_message(
                media
            )

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            logger.info(
                "Downloading Telegram message %s -> %s",
                media.message_id,
                destination,
            )

            if message.document is not None:

                with destination.open("wb") as file:

                    async with contextlib.aclosing(
                        self._read_range(
                            media,
                            0,
                            media.file_size - 1,
                            self.DOWNLOAD_PARALLEL_PARTS,
                        )
                    ) as chunks:

                        async for chunk in chunks:
                            file.write(chunk)

                return destination

            result = await self._worker.client.download_media(
                message,
                file=str(destination),
            )

            if result is None:

                raise TelegramDownloadError(
                    "Telegram download returned None."
                )

            return destination

        except Exception as exc:

            raise self._map_exception(
                exc
            ) from exc


    async def download(
        self,
        media: TelegramMedia,
    ):
        await self._worker.ensure_connected()

        message = await self._resolve_message(media)

        try:

            async for chunk in self._worker.client.iter_download(
                message,
                request_size=1024 * 1024,
            ):
                yield chunk
                
        except Exception as exc:

            raise self._map_exception(
                exc
            ) from exc
        

    async def delete(
        self,
        media: TelegramMedia,
    ) -> None:

        await self._worker.ensure_connected()

        try:

            entity = await self._worker.get_entity(
                media.chat_id,
            )

            await self._worker.client.delete_messages(
                entity,
                message_ids=media.message_id,
            )

            self._worker.invalidate_message(
                media.chat_id,
                media.message_id,
            )

        except Exception as exc:

            raise self._map_exception(
                exc
            ) from exc
        

    async def open_stream(
        self,
        media: TelegramMedia,
        byte_range: TelegramRange,
    ) -> AsyncGenerator[
        bytes,
        None,
    ]:

        await self._worker.ensure_connected()

        logger.info(

            "Opening Telegram stream "
            "message=%s "
            "range=%s-%s",

            media.message_id,

            byte_range.start,

            byte_range.end,
        )

        try:

            async with contextlib.aclosing(
                self._read_range(
                    media,
                    byte_range.start,
                    byte_range.end,
                    self.STREAM_PARALLEL_PARTS,
                )
            ) as chunks:

                async for chunk in chunks:
                    yield chunk

        except Exception as exc:

            raise self._map_exception(
                exc
            ) from exc
        

    