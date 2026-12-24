from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.media import Media
from app.db.models.media_thumbnail import (
    MediaThumbnail,
)


class MediaThumbnailRepository:

    def __init__(
        self,
        session: AsyncSession,
    ):
        self.session = session

    async def create(
        self,
        thumbnail: MediaThumbnail,
    ):
        self.session.add(
            thumbnail
        )

        await self.session.flush()

        return thumbnail

    async def get_by_media_id(
        self,
        media_id,
    ):
        stmt = select(
            MediaThumbnail
        ).where(
            MediaThumbnail.media_id
            == media_id
        )

        result = await self.session.execute(
            stmt
        )

        return (
            result.scalar_one_or_none()
        )
    

    async def get_for_user(
        self,
        thumbnail_id,
        user_id,
    ):
        stmt = (
            select(
                MediaThumbnail
            )
            .join(
                Media,
                Media.id
                == MediaThumbnail.media_id,
            )
            .where(
                MediaThumbnail.id
                == thumbnail_id,
                Media.user_id == user_id,
            )
        )

        result = (
            await self.session.execute(
                stmt
            )
        )

        return (
            result.scalar_one_or_none()
        )


    async def get_by_media_ids(
        self,
        media_ids,
    ):
        stmt = (
            select(MediaThumbnail)
            .where(
                MediaThumbnail.media_id.in_(
                    media_ids
                )
            )
        )

        result = await self.session.execute(
            stmt
        )

        return result.scalars().all()