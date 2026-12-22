"""Idempotency checks preventing duplicate order transitions from replayed events."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.order_event import OrderEvent


async def has_order_transition(
    session: AsyncSession,
    *,
    order_id: UUID,
    to_status: str,
) -> bool:
    """Return True if this order already recorded a transition to `to_status`."""
    result = await session.execute(
        select(OrderEvent.id)
        .where(OrderEvent.order_id == order_id, OrderEvent.to_status == to_status)
        .limit(1)
    )
    return result.scalar_one_or_none() is not None
