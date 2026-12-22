"""Processes ORDER_PLACED events received from Kafka."""

import json
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from twiggy_worker.simulators.order_status_simulator import simulate_order_lifecycle

logger = logging.getLogger(__name__)


def parse_order_event(raw_value: bytes) -> dict[str, Any] | None:
    """Decode and validate a Kafka JSON event envelope."""
    try:
        envelope = json.loads(raw_value.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        logger.warning("Skipping malformed Kafka order event")
        return None
    if not isinstance(envelope, dict):
        return None
    if "event_type" not in envelope or "payload" not in envelope:
        return None
    return envelope


async def process_order_event(
    session_factory: async_sessionmaker[AsyncSession],
    envelope: dict[str, Any],
    *,
    lifecycle_mode: str = "simulator",
    speed_multiplier: float = 15.0,
) -> list[str]:
    """Handle one decoded order event envelope idempotently."""
    if lifecycle_mode.strip().lower() != "simulator":
        return []

    event_type = envelope.get("event_type")
    if event_type != "ORDER_PLACED":
        return []

    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        return []

    raw_order_id = payload.get("order_id")
    if not raw_order_id:
        return []

    try:
        order_id = UUID(str(raw_order_id))
    except ValueError:
        logger.warning("Invalid order_id in ORDER_PLACED event: %s", raw_order_id)
        return []

    raw_eta = payload.get("estimated_delivery_minutes")
    eta_minutes = int(raw_eta) if isinstance(raw_eta, int | float) and raw_eta > 0 else 30

    return await simulate_order_lifecycle(
        session_factory,
        order_id,
        estimated_delivery_minutes=eta_minutes,
        speed_multiplier=speed_multiplier,
    )
