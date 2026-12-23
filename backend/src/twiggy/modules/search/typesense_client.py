"""Search projection helper wrapping Typesense with fail-safe fallback."""

import logging
from typing import Any

from twiggy.integrations.typesense import collection_name, get_typesense_client

logger = logging.getLogger(__name__)


def search_restaurant_external_ids(
    *,
    query: str,
    city: str | None = None,
    open_only: bool = True,
    limit: int = 20,
) -> list[str] | None:
    """Return matching external restaurant IDs from Typesense, or None on error."""
    filters: list[str] = []
    if city:
        escaped_city = city.replace("`", "")
        filters.append(f"city:=`{escaped_city}`")
    if open_only:
        filters.append("is_open:=true")

    params: dict[str, Any] = {
        "q": query.strip() or "*",
        "query_by": "name,description,cuisines,area",
        "per_page": limit,
        "sort_by": "rating:desc",
    }
    if filters:
        params["filter_by"] = " && ".join(filters)

    try:
        client = get_typesense_client()
        response: dict[str, Any] = (
            client.collections[collection_name("restaurants")].documents.search(params)
        )
        hits: list[dict[str, Any]] = response.get("hits", [])
        return [
            str(hit["document"]["external_id"])
            for hit in hits
            if "document" in hit and "external_id" in hit["document"]
        ]
    except Exception:
        logger.warning("Typesense search unavailable; falling back to PostgreSQL", exc_info=True)
        return None


def search_restaurant_hybrid_external_ids(
    *,
    query: str,
    city: str | None = None,
    diet: str | None = None,
    open_only: bool = True,
    max_price_for_two_paise: int | None = None,
    min_rating: float | None = None,
    limit: int = 20,
) -> list[str] | None:
    """Run keyword + vector hybrid search on the optional hybrid collection.

    Returns matching external IDs ordered by relevance, or None if unavailable.
    """
    cleaned = query.strip()
    if not cleaned:
        return None

    filters: list[str] = []
    if city:
        escaped_city = city.replace("`", "")
        filters.append(f"city:=`{escaped_city}`")
    if open_only:
        filters.append("is_open:=true")
    if diet == "veg":
        filters.append("is_veg_only:=true")
    elif diet == "jain":
        filters.append("is_jain_friendly:=true")
    if max_price_for_two_paise is not None:
        filters.append(f"price_for_two_paise:<={max_price_for_two_paise}")
    if min_rating is not None:
        filters.append(f"rating:>={min_rating}")

    params: dict[str, Any] = {
        "q": cleaned,
        "query_by": "name,description,cuisines,area,embedding",
        "exclude_fields": "embedding",
        "per_page": limit,
        "prefix": False,
        "drop_tokens_threshold": 0,
    }
    if filters:
        params["filter_by"] = " && ".join(filters)

    try:
        client = get_typesense_client()
        response: dict[str, Any] = (
            client.collections[collection_name("restaurants_hybrid")].documents.search(params)
        )
        hits: list[dict[str, Any]] = response.get("hits", [])
        results: list[str] = []
        for hit in hits:
            doc = hit.get("document")
            if not isinstance(doc, dict) or "external_id" not in doc:
                continue
            highlights = hit.get("highlights") or []
            has_text_match = isinstance(highlights, list) and len(highlights) > 0
            # Never return unrelated vector-only fallback hits for nonsense queries.
            vec_dist = hit.get("vector_distance")
            if not has_text_match:
                if vec_dist is None or float(vec_dist) > 0.35:
                    continue
            results.append(str(doc["external_id"]))
        return results
    except Exception:
        logger.debug("Typesense hybrid search unavailable; keeping SQL results", exc_info=True)
        return None
