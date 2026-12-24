"""Async Redis client helper for caching and rate limiting."""

import redis.asyncio as aioredis

from twiggy.config import get_settings

_redis_client: aioredis.Redis | None = None


def get_redis_client() -> aioredis.Redis:
    """Return a shared async Redis client configured from settings."""
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2.5,
            socket_timeout=2.5,
            retry_on_timeout=True,
        )
    return _redis_client


async def close_redis_client() -> None:
    """Close the shared Redis connection pool gracefully."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
