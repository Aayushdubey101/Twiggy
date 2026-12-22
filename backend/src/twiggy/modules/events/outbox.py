"""Transactional outbox publisher for reliable Kafka event delivery."""

import json
import logging
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.enums import OutboxStatus
from twiggy.database.models.outbox_event import OutboxEvent

logger = logging.getLogger(__name__)
MAX_OUTBOX_RETRIES = 5


class KafkaProducerLike(Protocol):
    """Minimal async interface required to publish outbox payloads."""

    async def send_and_wait(
        self,
        topic: str,
        value: bytes,
        key: bytes | None = None,
    ) -> object: ...


def serialize_outbox_event(event: OutboxEvent) -> bytes:
    """Encode an outbox row into a stable JSON event envelope."""
    envelope = {
        "event_id": str(event.id),
        "event_type": event.event_type,
        "aggregate_type": event.aggregate_type,
        "aggregate_id": event.aggregate_id,
        "payload": event.payload,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }
    return json.dumps(envelope).encode("utf-8")


async def publish_pending_outbox_events(
    session: AsyncSession,
    producer: KafkaProducerLike,
    *,
    batch_size: int = 50,
    max_retries: int = MAX_OUTBOX_RETRIES,
) -> tuple[int, int]:
    """Publish pending outbox rows to Kafka.

    Returns (published_count, failed_count). Order placement never waits on this.
    """
    stmt = (
        select(OutboxEvent)
        .where(OutboxEvent.status == OutboxStatus.PENDING.value)
        .order_by(OutboxEvent.created_at.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    events = list((await session.execute(stmt)).scalars().all())
    if not events:
        return 0, 0

    published = 0
    failed = 0
    now = datetime.now(UTC)

    for event in events:
        try:
            body = serialize_outbox_event(event)
            key = event.aggregate_id.encode("utf-8")
            await producer.send_and_wait(event.topic, value=body, key=key)
            event.status = OutboxStatus.PUBLISHED.value
            event.published_at = now
            event.last_error = None
            published += 1
        except Exception as exc:
            event.retry_count += 1
            event.last_error = str(exc)[:500]
            if event.retry_count >= max_retries:
                event.status = OutboxStatus.FAILED.value
            failed += 1
            logger.warning(
                "Failed to publish outbox event %s (retry %d/%d): %s",
                event.id,
                event.retry_count,
                max_retries,
                event.last_error,
            )

    await session.commit()
    return published, failed
