"""Unit tests for DB pool config, async Argon2 helpers, and Redis rate limiting."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from twiggy.api.middleware.rate_limit import RateLimitMiddleware
from twiggy.config import Settings
from twiggy.modules.auth.password_service import hash_password_async, verify_password_async


def test_db_pool_settings_defaults_are_configurable() -> None:
    cfg = Settings(db_pool_size=25, db_max_overflow=50, db_pool_timeout_seconds=10)
    assert cfg.db_pool_size == 25
    assert cfg.db_max_overflow == 50
    assert cfg.db_pool_timeout_seconds == 10


@pytest.mark.asyncio
async def test_async_argon2_hash_and_verify() -> None:
    hashed = await hash_password_async("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert await verify_password_async("StrongPass123!", hashed) is True
    assert await verify_password_async("WrongPass!", hashed) is False


@pytest.mark.asyncio
async def test_rate_limit_blocks_over_limit_and_sets_headers() -> None:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware)

    @app.get("/api/v1/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "true"}

    fake_redis = AsyncMock()
    fake_redis.incr.side_effect = [1, 2, 3]
    fake_redis.expire.return_value = True

    cfg = Settings(rate_limit_enabled=True, rate_limit_default_per_minute=2)
    with (
        patch("twiggy.api.middleware.rate_limit.get_settings", return_value=cfg),
        patch("twiggy.api.middleware.rate_limit.get_redis_client", return_value=fake_redis),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r1 = await client.get("/api/v1/ping")
            r2 = await client.get("/api/v1/ping")
            r3 = await client.get("/api/v1/ping")

    assert r1.status_code == 200
    assert r1.headers["X-RateLimit-Remaining"] == "1"
    assert r2.status_code == 200
    assert r2.headers["X-RateLimit-Remaining"] == "0"
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers


@pytest.mark.asyncio
async def test_rate_limit_fails_open_when_redis_is_unavailable() -> None:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware)

    @app.get("/api/v1/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "true"}

    broken_redis = AsyncMock()
    broken_redis.incr.side_effect = ConnectionError("redis down")

    cfg = Settings(rate_limit_enabled=True, rate_limit_default_per_minute=1)
    with (
        patch("twiggy.api.middleware.rate_limit.get_settings", return_value=cfg),
        patch("twiggy.api.middleware.rate_limit.get_redis_client", return_value=broken_redis),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r = await client.get("/api/v1/ping")

    assert r.status_code == 200
