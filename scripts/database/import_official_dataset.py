"""Idempotently import the official twiggy_genie_v1 dataset into PostgreSQL.

Preserves all existing records (dev_seed, users, carts, orders). Uses exact
official IDs (R001..R120 and D0001..D3000) as external_id values.

Author: Aayush Dubey
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any
from uuid import UUID

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = PROJECT_ROOT / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402

from twiggy.database.models.menu_item import MenuItem  # noqa: E402
from twiggy.database.models.restaurant import Restaurant  # noqa: E402
from twiggy.database.session import dispose_engine, get_session_factory  # noqa: E402

OFFICIAL_DIR = PROJECT_ROOT / "data" / "twiggy_genie_v1"
DATA_SOURCE = "twiggy_genie_v1"
VERIFICATION_STATUS = "official_dataset"

PRICE_BAND_TO_TWO_PAISE = {
    1: 30000,
    2: 60000,
    3: 100000,
    4: 180000,
}

VEG_TYPE_MAP = {
    "veg": "veg",
    "egg": "eggetarian",
    "nonveg": "nonveg",
    "jain": "jain",
}


def _spice_label(level: int | None) -> str | None:
    if level is None:
        return None
    if level <= 1:
        return "mild"
    if level <= 3:
        return "medium"
    return "hot"


def _split_open_hours(open_hours: str | None) -> tuple[str | None, str | None]:
    if not open_hours or "-" not in open_hours:
        return None, None
    parts = open_hours.strip().split("-", 1)
    opens = parts[0].strip()[:16] or None
    closes = parts[1].strip()[:16] or None
    return opens, closes


async def import_official() -> None:
    restaurants_raw: list[dict[str, Any]] = json.loads(
        (OFFICIAL_DIR / "restaurants.json").read_text(encoding="utf-8")
    )
    dishes_raw: list[dict[str, Any]] = json.loads(
        (OFFICIAL_DIR / "dishes.json").read_text(encoding="utf-8")
    )

    dishes_by_rest: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for dish in dishes_raw:
        dishes_by_rest[str(dish["restaurant_id"])].append(dish)

    rest_rows: list[dict[str, Any]] = []
    for row in restaurants_raw:
        ext_id = str(row["id"]).strip()
        rest_dishes = dishes_by_rest.get(ext_id, [])
        is_veg_only = bool(rest_dishes) and all(
            str(d.get("veg_type", "")).lower() in ("veg", "jain") for d in rest_dishes
        )
        is_jain_friendly = any(bool(d.get("jain_friendly", False)) for d in rest_dishes)
        avg_prep = (
            round(sum(int(d.get("prep_minutes", 20)) for d in rest_dishes) / len(rest_dishes))
            if rest_dishes
            else 25
        )
        price_band = int(row.get("price_band", 2))
        price_band = max(1, min(4, price_band))
        opens_at, closes_at = _split_open_hours(row.get("open_hours"))
        cuisine = str(row.get("cuisine", "")).strip()
        cuisines = [cuisine] if cuisine else []

        rating = max(0.0, min(5.0, float(row.get("rating", 0.0))))

        rest_rows.append(
            {
                "external_id": ext_id,
                "name": str(row["name"]).strip()[:200],
                "description": str(row.get("description") or "").strip() or None,
                "cuisines": cuisines,
                "city": str(row["city"]).strip()[:100],
                "area": None,
                "latitude": float(row["lat"]) if row.get("lat") is not None else None,
                "longitude": float(row["lng"]) if row.get("lng") is not None else None,
                "rating": rating,
                "avg_prep_time_minutes": max(0, avg_prep),
                "price_for_two_paise": PRICE_BAND_TO_TWO_PAISE.get(price_band, 60000),
                "price_band": price_band,
                "is_open": bool(row.get("is_open", True)),
                "is_veg_only": is_veg_only,
                "is_jain_friendly": is_jain_friendly,
                "opens_at": opens_at,
                "closes_at": closes_at,
                "data_source": DATA_SOURCE,
                "verification_status": VERIFICATION_STATUS,
            }
        )

    session_factory = get_session_factory()
    async with session_factory() as session:
        # Insert only non-existing external_ids; never overwrite existing records.
        stmt = (
            pg_insert(Restaurant)
            .values(rest_rows)
            .on_conflict_do_nothing(index_elements=["external_id"])
        )
        rest_res = await session.execute(stmt)
        inserted_rests = int(rest_res.rowcount or 0)

        official_ext_ids = [r["external_id"] for r in rest_rows]
        id_rows = (
            await session.execute(
                select(Restaurant.external_id, Restaurant.id).where(
                    Restaurant.external_id.in_(official_ext_ids)
                )
            )
        ).all()
        rest_id_map: dict[str, UUID] = {ext: rid for ext, rid in id_rows}

        dish_rows: list[dict[str, Any]] = []
        skipped_missing_rest = 0
        for row in dishes_raw:
            rest_ext = str(row["restaurant_id"]).strip()
            rest_uuid = rest_id_map.get(rest_ext)
            if rest_uuid is None:
                skipped_missing_rest += 1
                continue

            raw_veg = str(row.get("veg_type", "veg")).strip().lower()
            diet_type = VEG_TYPE_MAP.get(raw_veg, "veg")
            raw_spice = row.get("spice_level")
            spice_int = int(raw_spice) if raw_spice is not None else None
            if spice_int is not None:
                spice_int = max(0, min(5, spice_int))

            raw_price = float(row.get("price", 0))
            price_paise = max(0, round(raw_price * 100))

            raw_rating = row.get("rating")
            dish_rating = (
                max(0.0, min(5.0, float(raw_rating))) if raw_rating is not None else None
            )

            raw_allergens = row.get("allergens")
            allergens = (
                [str(a).strip().lower() for a in raw_allergens if str(a).strip()]
                if isinstance(raw_allergens, list)
                else None
            )

            dish_rows.append(
                {
                    "external_id": str(row["id"]).strip()[:100],
                    "restaurant_id": rest_uuid,
                    "name": str(row["name"]).strip()[:200],
                    "description": None,
                    "category": None,
                    "price_paise": price_paise,
                    "prep_time_minutes": max(0, int(row.get("prep_minutes", 15))),
                    "diet_type": diet_type,
                    "is_jain_friendly": bool(row.get("jain_friendly", False)),
                    "spice_level": _spice_label(spice_int),
                    "spice_level_int": spice_int,
                    "rating": dish_rating,
                    "allergens": allergens,
                    "is_available": True,
                    "data_source": DATA_SOURCE,
                    "verification_status": VERIFICATION_STATUS,
                }
            )

        inserted_dishes = 0
        for start in range(0, len(dish_rows), 500):
            chunk = dish_rows[start : start + 500]
            d_stmt = (
                pg_insert(MenuItem)
                .values(chunk)
                .on_conflict_do_nothing(index_elements=["external_id"])
            )
            d_res = await session.execute(d_stmt)
            inserted_dishes += int(d_res.rowcount or 0)

        await session.commit()

    await dispose_engine()
    print(
        f"Official dataset import complete: inserted {inserted_rests}/{len(rest_rows)} "
        f"restaurants, {inserted_dishes}/{len(dish_rows)} dishes "
        f"(skipped_missing_restaurant={skipped_missing_rest})."
    )


if __name__ == "__main__":
    asyncio.run(import_official())
