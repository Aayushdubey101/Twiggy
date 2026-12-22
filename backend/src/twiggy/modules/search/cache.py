"""Fail-open Redis JSON cache helper for hot restaurant and dish search queries.

Short TTL (60s by default) keeps repeated queries sub-millisecond while ensuring
stale catalog changes clear quickly. Never used for carts, orders, or payments.

Author: Aayush Dubey
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from twiggy.integrations.redis import get_redis_client

logger = logging.getLogger(__name__)

DEFAULT_SEARCH_CACHE_TTL_SECONDS = 60


def build_cache_key(namespace: str, params: dict[str, Any]) -> str:
    """Build a deterministic SHA-256 Redis key from normalized query parameters."""
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
    return f"twiggy:cache:{namespace}:{digest}"


async def get_cached_json(key: str) -> Any | None:
    """Fetch a cached JSON payload from Redis, failing open on errors."""
    try:
        raw = await get_redis_client().get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        logger.debug("Redis cache get skipped for %s", key, exc_info=True)
        return None


async def set_cached_json(
    key: str,
    payload: Any,
    ttl_seconds: int = DEFAULT_SEARCH_CACHE_TTL_SECONDS,
) -> None:
    """Store a JSON payload in Redis with TTL, failing open on errors."""
    try:
        serialized = json.dumps(payload, separators=(",", ":"), default=str)
        await get_redis_client().setex(key, ttl_seconds, serialized)
    except Exception:
        logger.debug("Redis cache set skipped for %s", key, exc_info=True)
