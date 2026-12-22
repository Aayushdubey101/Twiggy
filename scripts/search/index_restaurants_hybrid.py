"""Create and populate the Typesense hybrid vector collection for restaurants.

Reads restaurants from PostgreSQL (read-only) and indexes them into
`twiggy_restaurants_hybrid` using Typesense's built-in `ts/all-MiniLM-L12-v2`
embedding model. Does NOT modify or drop existing collections or Postgres rows.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import typesense
from sqlalchemy import select
from typesense.exceptions import ObjectNotFound

from twiggy.config import get_settings
from twiggy.database.models.restaurant import Restaurant
from twiggy.database.session import dispose_engine, get_session_factory
from twiggy.integrations.typesense import collection_name

SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "typesense"
    / "collections"
    / "restaurants_hybrid.json"
)


def _ensure_hybrid_collection(client: Any) -> str:
    schema: dict[str, Any] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    target_name = collection_name("restaurants_hybrid")
    schema["name"] = target_name
    try:
        client.collections[target_name].retrieve()
        print(f"Collection already exists: {target_name}")
    except ObjectNotFound:
        client.collections.create(schema)
        print(f"Created hybrid collection: {target_name}")
    return target_name


def _to_doc(row: Restaurant) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "external_id": row.external_id,
        "name": row.name,
        "description": row.description or "",
        "cuisines": list(row.cuisines or []),
        "city": row.city,
        "area": row.area or "",
        "rating": float(row.rating),
        "avg_prep_time_minutes": int(row.avg_prep_time_minutes),
        "price_for_two_paise": int(row.price_for_two_paise),
        "is_open": bool(row.is_open),
        "is_veg_only": bool(row.is_veg_only),
        "is_jain_friendly": bool(row.is_jain_friendly),
    }


def _create_indexing_client() -> Any:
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
            "connection_timeout_seconds": 180,
        }
    )


async def main() -> None:
    client = _create_indexing_client()
    target_name = _ensure_hybrid_collection(client)

    session_factory = get_session_factory()
    async with session_factory() as session:
        rows = list((await session.execute(select(Restaurant))).scalars().all())
    await dispose_engine()

    print(f"Indexing {len(rows)} restaurants into {target_name} (batch_size=50)...")
    batch_size = 50
    indexed = 0
    for start in range(0, len(rows), batch_size):
        batch = [_to_doc(r) for r in rows[start : start + batch_size]]
        client.collections[target_name].documents.import_(batch, {"action": "upsert"})
        indexed += len(batch)
        if indexed % 200 == 0 or indexed == len(rows):
            print(f"  indexed {indexed}/{len(rows)}")

    print(f"DONE: {indexed} restaurants indexed into {target_name}")


if __name__ == "__main__":
    asyncio.run(main())
