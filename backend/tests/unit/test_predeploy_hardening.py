"""Tests for pre-deployment hardening: DB memory model, tracing, preferences, and catalog invalidation."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from twiggy.database.models.genie_message import GenieMessage
from twiggy.modules.genie.audit_log_service import emit_trace_span
from twiggy.schemas.profile import ProfileUpdateRequest


def test_genie_message_model_table_and_columns() -> None:
    assert GenieMessage.__tablename__ == "genie_messages"
    cols = set(GenieMessage.__table__.columns.keys())
    assert {"id", "user_id", "conversation_id", "role", "content", "created_at"}.issubset(cols)


def test_emit_trace_span_masks_sensitive_attributes() -> None:
    span = emit_trace_span(
        "genie.turn",
        latency_ms=142,
        status="ok",
        attributes={"conversation_id": "abc", "token": "secret-jwt", "address": "123 St"},
    )
    assert span["span_name"] == "genie.turn"
    assert span["latency_ms"] == 142
    assert span["attributes"]["token"] == "***REDACTED***"
    assert span["attributes"]["address"] == "***REDACTED***"
    assert span["attributes"]["conversation_id"] == "abc"


def test_profile_update_allows_clearing_learned_preferences() -> None:
    req = ProfileUpdateRequest(favourite_dishes=[], usual_restaurants=[], preferred_spice_level=2)
    assert req.favourite_dishes == []
    assert req.usual_restaurants == []
    assert req.preferred_spice_level == 2


@pytest.mark.asyncio
async def test_catalog_invalidation_processor_handles_and_ignores_events() -> None:
    import sys
    from pathlib import Path

    worker_src = str(Path(__file__).resolve().parents[3] / "worker" / "src")
    if worker_src not in sys.path:
        sys.path.insert(0, worker_src)

    from twiggy_worker.processors.catalog_processor import process_catalog_event

    ignored = await process_catalog_event({"event_type": "ORDER_PLACED"})
    assert ignored["handled"] is False
    assert ignored["cleared_keys"] == 0

    with patch(
        "twiggy_worker.processors.catalog_processor.invalidate_cache_namespace",
        new=AsyncMock(return_value=2),
    ):
        handled = await process_catalog_event(
            {
                "event_type": "RESTAURANT_STATUS_CHANGED",
                "restaurant_id": "r-123",
                "status": "deleted",
            }
        )
    assert handled["handled"] is True
    assert handled["cleared_keys"] == 6
