"""Order confirmation token generation bound to user and cart version."""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.config import get_settings
from twiggy.database.models.order_confirmation import OrderConfirmation
from twiggy.database.repositories.confirmation_repository import ConfirmationRepository


class ConfirmationService:
    """Issues expiring, single-use confirmation records stored in PostgreSQL."""

    def __init__(self, session: AsyncSession) -> None:
        self._confirmations = ConfirmationRepository(session)

    async def issue_confirmation(
        self,
        *,
        user_id: UUID,
        cart_id: UUID,
        cart_version: int,
        total_paise: int,
        requires_high_value_approval: bool,
    ) -> OrderConfirmation:
        ttl_seconds = get_settings().confirmation_ttl_seconds
        now = datetime.now(UTC)
        record = OrderConfirmation(
            confirmation_id=f"cfm_{secrets.token_urlsafe(24)}",
            user_id=user_id,
            cart_id=cart_id,
            cart_version=cart_version,
            total_paise=total_paise,
            requires_high_value_approval=requires_high_value_approval,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )
        return await self._confirmations.add(record)
