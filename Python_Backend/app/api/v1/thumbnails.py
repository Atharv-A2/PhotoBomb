from fastapi import APIRouter
from fastapi import Depends
from fastapi.responses import FileResponse
from fastapi import HTTPException
from uuid import UUID

from sqlalchemy.ext.asyncio import (
    AsyncSession,
)

from app.core.dependencies.auth import (
    get_current_user,
)
from app.db.models.user import User
from app.db.session.session import (
    get_db,
)

from app.db.repositories.media_thumbnail_repository import (
    MediaThumbnailRepository,
)

router = APIRouter(
    prefix="/thumbnails",
    tags=["Thumbnails"],
)


@router.get(
    "/{thumbnail_id}"
)
async def get_thumbnail(
    thumbnail_id: UUID,
    current_user: User =
        Depends(
            get_current_user
        ),
    session: AsyncSession =
        Depends(get_db),
):
    repo = (
        MediaThumbnailRepository(
            session
        )
    )

    thumbnail = (
        await repo.get_for_user(
            thumbnail_id,
            current_user.id,
        )
    )

    if thumbnail is None:
        raise HTTPException(
            status_code=404,
            detail="Thumbnail not found",
        )

    return FileResponse(
        thumbnail.path,
        media_type="image/webp",
    )


