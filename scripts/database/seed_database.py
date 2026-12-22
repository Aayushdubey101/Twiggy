"""Idempotently seed PostgreSQL with restaurants and dishes from data/raw/."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = PROJECT_ROOT / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy import select  # noqa: E402

from twiggy.database.models.menu_item import MenuItem  # noqa: E402
from twiggy.database.models.restaurant import Restaurant  # noqa: E402
from twiggy.database.session import dispose_engine, get_session_factory  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"


async def seed() -> None:
    restaurants_raw: list[dict[str, Any]] = json.loads(
        (RAW_DIR / "restaurants.json").read_text(encoding="utf-8")
    )
    dishes_raw: list[dict[str, Any]] = json.loads(
        (RAW_DIR / "dishes.json").read_text(encoding="utf-8")
    )

    session_factory = get_session_factory()
    async with session_factory() as session:
        existing_rests = {
            r.external_id: r
            for r in (await session.execute(select(Restaurant))).scalars().all()
        }
        rest_id_map: dict[str, UUID] = {}
        inserted_rests = 0

        for row in restaurants_raw:
            ext_id = row["external_id"]
            if ext_id in existing_rests:
                rest_id_map[ext_id] = existing_rests[ext_id].id
                continue
            rest = Restaurant(
                external_id=ext_id,
                name=row["name"],
                description=row.get("description"),
                cuisines=row.get("cuisines", []),
                city=row["city"],
                area=row.get("area"),
                latitude=row.get("latitude"),
                longitude=row.get("longitude"),
                rating=float(row.get("rating", 0.0)),
                avg_prep_time_minutes=int(row.get("avg_prep_time_minutes", 25)),
                price_for_two_paise=int(row.get("price_for_two_paise", 0)),
                is_open=bool(row.get("is_open", True)),
                is_veg_only=bool(row.get("is_veg_only", False)),
                is_jain_friendly=bool(row.get("is_jain_friendly", False)),
                opens_at=row.get("opens_at"),
                closes_at=row.get("closes_at"),
            )
            session.add(rest)
            await session.flush()
            rest_id_map[ext_id] = rest.id
            inserted_rests += 1

        existing_dishes = set(
            (await session.execute(select(MenuItem.external_id))).scalars().all()
        )
        pending_dishes: list[MenuItem] = []
        inserted_dishes = 0

        for row in dishes_raw:
            ext_id = row["external_id"]
            if ext_id in existing_dishes:
                continue
            rest_id = rest_id_map.get(row["restaurant_external_id"])
            if rest_id is None:
                continue
            pending_dishes.append(
                MenuItem(
                    external_id=ext_id,
                    restaurant_id=rest_id,
                    name=row["name"],
                    description=row.get("description"),
                    category=row.get("category"),
                    price_paise=int(row["price_paise"]),
                    prep_time_minutes=int(row.get("prep_time_minutes", 15)),
                    diet_type=row["diet_type"],
                    is_jain_friendly=bool(row.get("is_jain_friendly", False)),
                    spice_level=row.get("spice_level"),
                    allergens=row.get("allergens"),
                    is_available=bool(row.get("is_available", True)),
                )
            )
            inserted_dishes += 1
            if len(pending_dishes) >= 1000:
                session.add_all(pending_dishes)
                await session.flush()
                pending_dishes.clear()

        if pending_dishes:
            session.add_all(pending_dishes)
            await session.flush()

        await session.commit()

    await dispose_engine()
    print(
        f"Seed complete: inserted {inserted_rests} new restaurants "
        f"(total mapped: {len(rest_id_map)}) and {inserted_dishes} new dishes."
    )


if __name__ == "__main__":
    asyncio.run(seed())
