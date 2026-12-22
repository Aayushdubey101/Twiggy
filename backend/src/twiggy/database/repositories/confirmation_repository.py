"""Repository for order confirmation token persistence and atomic consumption."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.order_confirmation import OrderConfirmation


class ConfirmationRepository:
    """Data access methods for OrderConfirmation records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_confirmation_id(self, confirmation_id: str) -> OrderConfirmation | None:
        result = await self._session.execute(
            select(OrderConfirmation).where(
                OrderConfirmation.confirmation_id == confirmation_id
            )
        )
        return result.scalar_one_or_none()

    async def add(self, confirmation: OrderConfirmation) -> OrderConfirmation:
        self._session.add(confirmation)
        await self._session.flush()
        return confirmation

    async def consume_atomically(
        self,
        *,
        confirmation_id: str,
        user_id: UUID,
        cart_version: int,
        now: datetime,
    ) -> OrderConfirmation | None:
        """Consume a valid confirmation token exactly once inside an active transaction."""
        stmt = (
            update(OrderConfirmation)
            .where(
                OrderConfirmation.confirmation_id == confirmation_id,
                OrderConfirmation.user_id == user_id,
                OrderConfirmation.cart_version == cart_version,
                OrderConfirmation.consumed_at.is_(None),
                OrderConfirmation.expires_at > now,
            )
            .values(consumed_at=now)
            .returning(OrderConfirmation)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
