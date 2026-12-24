from pydantic import BaseModel


class MediaStatusResponse(BaseModel):

    media_id: str

    status: str

    # Telegram upload percentage, only while UPLOADING_TELEGRAM
    progress: int | None = None