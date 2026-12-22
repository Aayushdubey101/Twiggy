"""Typesense client factory for search projection queries."""

from functools import lru_cache
from typing import Any

import typesense

from twiggy.config import get_settings


@lru_cache(maxsize=1)
def get_typesense_client() -> Any:
    """Return a lazily initialized Typesense client."""
    settings = get_settings()
    return typesense.Client(
        {
            "nodes": [
                {
                    "host": settings.typesense_host,
                    "port": settings.typesense_port,
                    "protocol": settings.typesense_protocol,
                }
            ],
            "api_key": settings.typesense_api_key,
            "connection_timeout_seconds": 3,
        }
    )


def collection_name(base_name: str) -> str:
    """Prefix a Typesense collection name using environment config."""
    settings = get_settings()
    return f"{settings.typesense_collection_prefix}{base_name}"
