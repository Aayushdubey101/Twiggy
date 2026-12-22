"""Repository for restaurant catalog queries."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.restaurant import Restaurant


class RestaurantRepository:
    """Data access methods for Restaurant records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, restaurant_id: UUID) -> Restaurant | None:
        result = await self._session.execute(
            select(Restaurant).where(Restaurant.id == restaurant_id)
        )
        return result.scalar_one_or_none()

    async def get_by_external_id(self, external_id: str) -> Restaurant | None:
        result = await self._session.execute(
            select(Restaurant).where(Restaurant.external_id == external_id)
        )
        return result.scalar_one_or_none()

    async def list_by_city(
        self,
        city: str,
        *,
        open_only: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Restaurant]:
        stmt = select(Restaurant).where(Restaurant.city.ilike(city))
        if open_only:
            stmt = stmt.where(Restaurant.is_open.is_(True))
        stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.name.asc()).limit(limit).offset(
            offset
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
