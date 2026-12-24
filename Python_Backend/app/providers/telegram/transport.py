from __future__ import annotations

import asyncio
import logging
from contextlib import aclosing
from pathlib import Path
from typing import AsyncGenerator, Callable

from app.providers.telegram.models import (
    TelegramMedia,
    TelegramRange,
    TelegramStreamHandle,
)

from app.providers.telegram.operations import (
    TelegramOperations,
)

from app.providers.telegram.worker import (
    TelegramWorker,
)

logger = logging.getLogger(__name__)


class TelegramTransport:

    def __init__(self):

        self._worker = (
            TelegramWorker.instance()
        )

        self._operations = (
            TelegramOperations(
                self._worker
            )
        )


    def start(
        self,
    ) -> None:

        self._worker.start()


    def shutdown(
        self,
    ) -> None:

        self._worker.shutdown()


    def send_to_saved_messages(
        self,
        text: str,
        timeout: int,
    ) -> None:

        self._worker.submit(
            self._operations.send_to_saved_messages(
                text
            ),
            timeout=timeout,
        )


    def upload(
        self,
        chat_id: int,
        path: Path,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> TelegramMedia:

        logger.info(
            "Uploading %s",
            path.name,
        )

        return self._worker.submit(

            self._operations.upload_document(

                chat_id,

                path,

                progress_callback,
            ),
            timeout = self._worker.UPLOAD_TIMEOUT
        )
    

    def download_to_path(
        self,
        media: TelegramMedia,
        destination: Path,
    ) -> Path:

        logger.info(
            "Downloading %s",
            media.message_id,
        )

        return self._worker.submit(

            self._operations.download_to_path(

                media,

                destination,
            ),
            timeout=self._worker.DOWNLOAD_TIMEOUT
        )
    
    async def download(
        self,
        media: TelegramMedia,
    ) -> AsyncGenerator[bytes, None]:
        
        logger.info(
            "Opening Download stream %s",
            media.message_id,
        )

        async with aclosing(
            self._consume_generator(
                lambda: self._operations.download(media)
            )
        ) as chunks:
            async for chunk in chunks:
                yield chunk
    

    def delete(
        self,
        media: TelegramMedia,
    ) -> None:

        logger.info(
            "Deleting %s",
            media.message_id,
        )

        self._worker.submit(

            self._operations.delete(
                media
            )
        )
    

    def read_stream(
        self,
        handle: TelegramStreamHandle,
    ) -> bytes | None:

        return self._worker.read_stream(
            handle
        )
    

    def close_stream(
        self,
        handle: TelegramStreamHandle,
    ) -> None:

        self._worker.close_stream(
            handle
        )


    def stream_exists(
        self,
        handle: TelegramStreamHandle,
    ) -> bool:

        return self._worker.stream_exists(
            handle
        )
    

    async def stream(
        self,
        media: TelegramMedia,
        byte_range: TelegramRange,
    ) -> AsyncGenerator[bytes, None]:
        
        logger.info(
            "Opening stream %s",
            media.message_id,
        )
        
        async with aclosing(
            self._consume_generator(
                lambda: self._operations.open_stream(media, byte_range)
            )
        ) as chunks:
            async for chunk in chunks:
                yield chunk


    async def _await_sync(
        self,
        func,
        *args,
    ):
        """
        Execute a synchronous transport operation without
        blocking the FastAPI event loop.
        """
        return await asyncio.to_thread(
            func,
            *args,
        )
    

    async def _consume_generator(self, factory):

        handle = self._worker.submit_generator(
            factory
        )

        try:
            while True:
                chunk = await self._await_sync(
                    self.read_stream,
                    handle,
                )

                if chunk is None:
                    break

                yield chunk

        finally:
            #
            # Must not await: when a client disconnects, this
            # task is cancelled and an awaited close would be
            # cancelled before it starts.
            #
            self._worker.close_stream_nowait(
                handle
            )