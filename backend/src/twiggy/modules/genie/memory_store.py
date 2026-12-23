"""PostgreSQL-backed conversation persistence for Twiggy Genie."""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.genie_message import GenieMessage

logger = logging.getLogger(__name__)


async def load_persisted_turns(
    session: AsyncSession,
    *,
    user_id: UUID,
    conversation_id: str,
    limit: int = 24,
) -> list[tuple[str, str]]:
    """Load recent (user, assistant) turn pairs from PostgreSQL (fail-open)."""
    try:
        stmt = (
            select(GenieMessage)
            .where(
                GenieMessage.user_id == user_id,
                GenieMessage.conversation_id == conversation_id,
            )
            .order_by(GenieMessage.created_at.desc())
            .limit(max(2, limit))
        )
        rows = list((await session.execute(stmt)).scalars().all())
        rows.reverse()

        turns: list[tuple[str, str]] = []
        pending_user: str | None = None
        for row in rows:
            if row.role == "user":
                pending_user = row.content
            elif row.role == "assistant" and pending_user is not None:
                turns.append((pending_user, row.content))
                pending_user = None
        return turns
    except Exception as exc:
        logger.warning("Failed loading persisted Genie history: %s", exc)
        return []


async def save_persisted_turn(
    session: AsyncSession,
    *,
    user_id: UUID,
    conversation_id: str,
    user_message: str,
    assistant_reply: str,
) -> None:
    """Persist a user+assistant turn pair into PostgreSQL (fail-open)."""
    try:
        session.add(
            GenieMessage(
                user_id=user_id,
                conversation_id=conversation_id,
                role="user",
                content=user_message,
            )
        )
        session.add(
            GenieMessage(
                user_id=user_id,
                conversation_id=conversation_id,
                role="assistant",
                content=assistant_reply,
            )
        )
        await session.commit()
    except Exception as exc:
        await session.rollback()
        logger.warning("Failed saving persisted Genie turn: %s", exc)
