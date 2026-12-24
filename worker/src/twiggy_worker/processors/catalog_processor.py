"""Catalog event processor for live Redis cache & Typesense invalidation."""

from __future__ import annotations

import logging
from typing import Any

from twiggy.modules.search.cache import invalidate_cache_namespace

logger = logging.getLogger(__name__)

CATALOG_INVALIDATION_EVENTS = {
    "CATALOG_ITEM_UPDATED",
    "RESTAURANT_STATUS_CHANGED",
}


async def process_catalog_event(event: dict[str, Any]) -> dict[str, Any]:
    """Invalidate stale Redis search/menu caches when catalog status or prices change.

    Returns a structured summary suitable for worker logs and unit tests.
    """
    event_type = str(event.get("event_type", "")).upper()
    if event_type not in CATALOG_INVALIDATION_EVENTS:
        return {"handled": False, "event_type": event_type, "cleared_keys": 0}

    cleared = 0
    for namespace in ("restaurants", "dishes", "menus"):
        cleared += await invalidate_cache_namespace(namespace)

    restaurant_id = event.get("restaurant_id")
    status = str(event.get("status", "")).lower()
    logger.info(
        "Catalog invalidation processed: type=%s restaurant_id=%s status=%s cleared_keys=%s",
        event_type,
        restaurant_id,
        status,
        cleared,
    )
    return {
        "handled": True,
        "event_type": event_type,
        "restaurant_id": restaurant_id,
        "status": status,
        "cleared_keys": cleared,
    }
