"""Batch-index restaurants and menu items from PostgreSQL into Typesense.

Uses keyset/offset batching so large catalogs (21K+ restaurants, 500K+ dishes)
never load all rows into RAM at once. Safe to re-run (uses upsert).

Author: Aayush Dubey
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = PROJECT_ROOT / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy import func, select  # noqa: E402

from twiggy.database.models.menu_item import MenuItem  # noqa: E402
from twiggy.database.models.restaurant import Restaurant  # noqa: E402
from twiggy.database.session import dispose_engine, get_session_factory  # noqa: E402
from twiggy.integrations.typesense import collection_name, get_typesense_client  # noqa: E402


def _rest_to_doc(r: Restaurant) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "external_id": r.external_id,
        "name": r.name,
        "description": r.description or "",
        "cuisines": list(r.cuisines or []),
        "city": r.city,
        "area": r.area or "",
        "rating": float(r.rating),
        "avg_prep_time_minutes": int(r.avg_prep_time_minutes),
        "price_for_two_paise": int(r.price_for_two_paise),
        "is_open": bool(r.is_open),
        "is_veg_only": bool(r.is_veg_only),
        "is_jain_friendly": bool(r.is_jain_friendly),
    }


def _dish_to_doc(d: MenuItem) -> dict[str, Any]:
    return {
        "id": str(d.id),
        "external_id": d.external_id,
        "restaurant_id": str(d.restaurant_id),
        "name": d.name,
        "description": d.description or "",
        "category": d.category or "",
        "price_paise": int(d.price_paise),
        "prep_time_minutes": int(d.prep_time_minutes),
        "diet_type": d.diet_type,
        "is_jain_friendly": bool(d.is_jain_friendly),
        "spice_level": d.spice_level or "",
        "allergens": list(d.allergens) if d.allergens is not None else [],
        "allergens_known": d.allergens is not None,
        "is_available": bool(d.is_available),
    }


async def index_all(batch_size: int = 500, skip_dishes: bool = False) -> None:
    client: Any = get_typesense_client()
    rest_col = collection_name("restaurants")
    dish_col = collection_name("menu_items")
    session_factory = get_session_factory()

    rest_total = 0
    rest_indexed = 0
    offset = 0
    async with session_factory() as session:
        rest_count_q = select(func.count()).select_from(Restaurant)
        rest_total = int((await session.execute(rest_count_q)).scalar_one())
        while True:
            rows = list(
                (
                    await session.execute(
                        select(Restaurant).order_by(Restaurant.id).limit(batch_size).offset(offset)
                    )
                )
                .scalars()
                .all()
            )
            if not rows:
                break
            docs = [_rest_to_doc(r) for r in rows]
            client.collections[rest_col].documents.import_(docs, {"action": "upsert"})
            rest_indexed += len(docs)
            offset += len(rows)
            if rest_indexed % 2500 == 0 or rest_indexed == rest_total:
                print(f"  restaurants: {rest_indexed}/{rest_total}")

        dish_indexed = 0
        dish_total = 0
        if not skip_dishes:
            dish_count_q = select(func.count()).select_from(MenuItem)
            dish_total = int((await session.execute(dish_count_q)).scalar_one())
            d_offset = 0
            while True:
                d_rows = list(
                    (
                        await session.execute(
                            select(MenuItem)
                            .order_by(MenuItem.id)
                            .limit(batch_size)
                            .offset(d_offset)
                        )
                    )
                    .scalars()
                    .all()
                )
                if not d_rows:
                    break
                d_docs = [_dish_to_doc(d) for d in d_rows]
                client.collections[dish_col].documents.import_(d_docs, {"action": "upsert"})
                dish_indexed += len(d_docs)
                d_offset += len(d_rows)
                if dish_indexed % 5000 == 0 or dish_indexed == dish_total:
                    print(f"  menu_items: {dish_indexed}/{dish_total}")

    await dispose_engine()
    print(f"DONE: indexed {rest_indexed} restaurants into '{rest_col}'.")
    if not skip_dishes:
        print(f"DONE: indexed {dish_indexed} menu items into '{dish_col}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch index catalog into Typesense")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--skip-dishes", action="store_true")
    args = parser.parse_args()
    asyncio.run(index_all(batch_size=args.batch_size, skip_dishes=args.skip_dishes))


if __name__ == "__main__":
    main()
