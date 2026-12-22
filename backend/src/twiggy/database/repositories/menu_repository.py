"""Repository for menu item catalog queries."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.menu_item import MenuItem


class MenuRepository:
    """Data access methods for MenuItem records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, menu_item_id: UUID) -> MenuItem | None:
        result = await self._session.execute(
            select(MenuItem).where(MenuItem.id == menu_item_id)
        )
        return result.scalar_one_or_none()

    async def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        available_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MenuItem]:
        stmt = select(MenuItem).where(MenuItem.restaurant_id == restaurant_id)
        if available_only:
            stmt = stmt.where(MenuItem.is_available.is_(True))
        stmt = stmt.order_by(MenuItem.category.asc(), MenuItem.name.asc()).limit(limit).offset(
            offset
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
