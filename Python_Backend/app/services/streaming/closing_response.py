from fastapi.responses import StreamingResponse


class ClosingStreamingResponse(StreamingResponse):
    """
    Closes the body generator as soon as the response ends.

    Starlette leaves that to garbage collection, so a client that
    skips or disconnects would keep the Telegram stream open.
    """

    async def __call__(
        self,
        scope,
        receive,
        send,
    ) -> None:

        try:
            await super().__call__(
                scope,
                receive,
                send,
            )

        finally:
            await self.body_iterator.aclose()
