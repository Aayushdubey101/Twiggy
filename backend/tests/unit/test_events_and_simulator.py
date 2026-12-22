"""Unit tests for Kafka topics, outbox publishing, retry backoff, and order simulation."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from twiggy.core.enums import OrderStatus, OutboxStatus
from twiggy.database.models.order import Order
from twiggy.database.models.outbox_event import OutboxEvent
from twiggy.modules.events.outbox import publish_pending_outbox_events, serialize_outbox_event
from twiggy.modules.events.topics import order_events_topic
from twiggy.modules.location.distance_calculator import haversine_km, resolve_point

WORKER_SRC = str(Path(__file__).resolve().parents[3] / "worker" / "src")
if WORKER_SRC not in sys.path:
    sys.path.insert(0, WORKER_SRC)

from twiggy_worker.processors.order_processor import parse_order_event  # noqa: E402
from twiggy_worker.reliability.retry import compute_backoff_seconds  # noqa: E402
from twiggy_worker.simulators.order_status_simulator import (  # noqa: E402
    advance_order_once,
    compute_dynamic_step_delays,
)


def test_order_events_topic_uses_prefix() -> None:
    assert order_events_topic("twiggy.") == "twiggy.order.events"
    assert order_events_topic("prod.") == "prod.order.events"


def test_serialize_and_parse_outbox_event_roundtrip() -> None:
    event = OutboxEvent(
        id=uuid4(),
        topic="twiggy.order.events",
        event_type="ORDER_PLACED",
        aggregate_type="order",
        aggregate_id="order-123",
        payload={"order_id": "order-123", "status": "PLACED"},
        status=OutboxStatus.PENDING.value,
        created_at=datetime.now(UTC),
    )
    raw = serialize_outbox_event(event)
    parsed = parse_order_event(raw)
    assert parsed is not None
    assert parsed["event_type"] == "ORDER_PLACED"
    assert json.loads(raw)["aggregate_id"] == "order-123"
    assert parse_order_event(b"not-json") is None


def test_compute_backoff_is_bounded() -> None:
    assert compute_backoff_seconds(0) == 0.0
    assert compute_backoff_seconds(1, base_seconds=0.5) == 0.5
    assert compute_backoff_seconds(2, base_seconds=0.5) == 1.0
    assert compute_backoff_seconds(10, base_seconds=0.5, cap_seconds=5.0) == 5.0


@pytest.mark.asyncio
async def test_publish_pending_outbox_marks_published_and_handles_failure() -> None:
    ok_event = OutboxEvent(
        id=uuid4(),
        topic="twiggy.order.events",
        event_type="ORDER_PLACED",
        aggregate_type="order",
        aggregate_id="ok-1",
        payload={"order_id": "ok-1"},
        status=OutboxStatus.PENDING.value,
        retry_count=0,
    )
    bad_event = OutboxEvent(
        id=uuid4(),
        topic="twiggy.order.events",
        event_type="ORDER_PLACED",
        aggregate_type="order",
        aggregate_id="bad-1",
        payload={"order_id": "bad-1"},
        status=OutboxStatus.PENDING.value,
        retry_count=4,
    )

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [ok_event, bad_event]
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars

    session = AsyncMock()
    session.execute.return_value = mock_result

    producer = AsyncMock()
    producer.send_and_wait.side_effect = [None, RuntimeError("kafka down")]

    published, failed = await publish_pending_outbox_events(
        session,
        producer,
        max_retries=5,
    )

    assert (published, failed) == (1, 1)
    assert ok_event.status == OutboxStatus.PUBLISHED.value
    assert ok_event.published_at is not None
    assert bad_event.status == OutboxStatus.FAILED.value
    assert bad_event.retry_count == 5
    assert "kafka down" in (bad_event.last_error or "")
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_advance_order_once_skips_cancelled_orders() -> None:
    cancelled_order = Order(
        id=uuid4(),
        user_id=uuid4(),
        restaurant_id=uuid4(),
        status=OrderStatus.CANCELLED.value,
        subtotal_paise=10000,
        delivery_fee_paise=3000,
        tax_paise=500,
        total_paise=13500,
        estimated_delivery_minutes=30,
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = cancelled_order

    session = AsyncMock()
    session.execute.return_value = mock_result

    new_status = await advance_order_once(session, cancelled_order.id)
    assert new_status is None
    session.commit.assert_not_awaited()


def test_dynamic_step_delays_scale_proportionally_with_eta() -> None:
    short = compute_dynamic_step_delays(20, speed_multiplier=10.0)
    long = compute_dynamic_step_delays(50, speed_multiplier=10.0)
    assert len(short) == 4
    assert sum(long) > sum(short)
    assert short[2] > short[0]  # OUT_FOR_DELIVERY takes longer than ACCEPTED


def test_distance_calculator_returns_valid_city_coords_and_km() -> None:
    lat1, lng1 = resolve_point("Prayagraj", "Civil Lines")
    lat2, lng2 = resolve_point("Prayagraj", "Naini")
    dist = haversine_km(lat1, lng1, lat2, lng2)
    assert 0.0 < dist < 20.0

