"""Repository for order, order item, and order event queries."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.order import Order
from twiggy.database.models.order_event import OrderEvent
from twiggy.database.models.order_item import OrderItem


class OrderRepository:
    """Data access methods for Order aggregate records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id_for_user(self, order_id: UUID, user_id: UUID) -> Order | None:
        result = await self._session.execute(
            select(Order).where(Order.id == order_id, Order.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> Order | None:
        result = await self._session.execute(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Order]:
        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_items(self, order_id: UUID) -> list[OrderItem]:
        result = await self._session.execute(
            select(OrderItem).where(OrderItem.order_id == order_id)
        )
        return list(result.scalars().all())

    async def list_events(self, order_id: UUID) -> list[OrderEvent]:
        result = await self._session.execute(
            select(OrderEvent)
            .where(OrderEvent.order_id == order_id)
            .order_by(OrderEvent.created_at.asc())
        )
        return list(result.scalars().all())

    async def add(self, order: Order) -> Order:
        self._session.add(order)
        await self._session.flush()
        return order
