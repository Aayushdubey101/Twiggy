"""Unit tests for backend foundation, error handling, health probes, and ORM metadata."""

import json
import logging

import pytest
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient

from twiggy.config import Settings
from twiggy.core.enums import DietType, OrderStatus
from twiggy.core.exceptions import GuardrailViolationError
from twiggy.core.logging import JsonLogFormatter, request_id_var
from twiggy.database import models as _models  # noqa: F401
from twiggy.database.base import Base
from twiggy.main import create_app


def test_settings_normalizes_log_level_and_cors() -> None:
    settings = Settings(
        log_level=" debug ",
        cors_origins="http://localhost:3000, https://twiggy.example.com",
    )
    assert settings.log_level == "DEBUG"
    assert settings.cors_origin_list == [
        "http://localhost:3000",
        "https://twiggy.example.com",
    ]


def test_json_log_formatter_includes_request_id() -> None:
    formatter = JsonLogFormatter()
    token = request_id_var.set("req-123")
    try:
        record = logging.LogRecord(
            name="twiggy.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        payload = json.loads(formatter.format(record))
    finally:
        request_id_var.reset(token)

    assert payload["level"] == "INFO"
    assert payload["message"] == "hello"
    assert payload["request_id"] == "req-123"


def test_orm_metadata_contains_all_core_tables() -> None:
    expected = {
        "users",
        "restaurants",
        "menu_items",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "order_confirmations",
        "order_events",
        "outbox_events",
    }
    assert expected.issubset(Base.metadata.tables.keys())
    assert {d.value for d in DietType} == {"veg", "jain", "eggetarian", "nonveg"}
    assert OrderStatus.PLACED.value == "PLACED"


@pytest.mark.asyncio
async def test_liveness_endpoint_sets_request_id_header() -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health/live", headers={"X-Request-ID": "trace-abc"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-abc"
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "twiggy-backend"


@pytest.mark.asyncio
async def test_app_error_handler_returns_structured_envelope() -> None:
    app = create_app()
    probe_router = APIRouter()

    @probe_router.get("/_test/guardrail")
    async def trigger_guardrail() -> None:
        raise GuardrailViolationError("Allergen detected", details={"allergen": "peanut"})

    app.include_router(probe_router)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/guardrail")

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "guardrail_violation"
    assert body["error"]["message"] == "Allergen detected"
    assert body["error"]["details"] == {"allergen": "peanut"}
    assert body["error"]["request_id"]
