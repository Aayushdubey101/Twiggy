"""Fetch and idempotently import real Indian restaurants from OpenStreetMap.

Uses the public Overpass API (ODbL license; attribution: OpenStreetMap
contributors). Caches each city's response under data/raw/osm_cache/ so runs
are polite, rate-limit-friendly, and restartable.

Honesty policy:
- Stores real OSM names, coordinates, areas, cuisines, and simple open hours.
- Does NOT invent ratings, price bands, or fake menus. Missing values stay
  NULL / 0 with data_source='openstreetmap' and verification_status='osm_verified'.
- Never overwrites existing restaurants (ON CONFLICT DO NOTHING).

Author: Aayush Dubey
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = PROJECT_ROOT / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402

from twiggy.database.models.restaurant import Restaurant  # noqa: E402
from twiggy.database.session import dispose_engine, get_session_factory  # noqa: E402

CACHE_DIR = PROJECT_ROOT / "data" / "raw" / "osm_cache"
DATA_SOURCE = "openstreetmap"
VERIFICATION_STATUS = "osm_verified"

OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]

# (City, center_lat, center_lng, radius_meters)
INDIAN_CITIES: list[tuple[str, float, float, int]] = [
    ("Bengaluru", 12.9716, 77.5946, 22000),
    ("Mumbai", 19.0760, 72.8777, 24000),
    ("Delhi", 28.6139, 77.2090, 24000),
    ("Hyderabad", 17.3850, 78.4867, 22000),
    ("Chennai", 13.0827, 80.2707, 22000),
    ("Kolkata", 22.5726, 88.3639, 20000),
    ("Pune", 18.5204, 73.8567, 20000),
    ("Ahmedabad", 23.0225, 72.5714, 18000),
    ("Jaipur", 26.9124, 75.7873, 18000),
    ("Lucknow", 26.8467, 80.9462, 18000),
    ("Prayagraj", 25.4358, 81.8463, 16000),
    ("Kanpur", 26.4499, 80.3319, 16000),
    ("Varanasi", 25.3176, 82.9739, 16000),
    ("Noida", 28.5355, 77.3910, 16000),
    ("Gurugram", 28.4595, 77.0266, 16000),
    ("Chandigarh", 30.7333, 76.7794, 15000),
    ("Indore", 22.7196, 75.8577, 16000),
    ("Bhopal", 23.2599, 77.4126, 16000),
    ("Nagpur", 21.1458, 79.0882, 16000),
    ("Surat", 21.1702, 72.8311, 16000),
    ("Kochi", 9.9312, 76.2673, 18000),
    ("Coimbatore", 11.0168, 76.9558, 16000),
    ("Udaipur", 24.5854, 73.7125, 14000),
    ("Agra", 27.1767, 78.0081, 15000),
    ("Patna", 25.5941, 85.1376, 15000),
    ("Bhubaneswar", 20.2961, 85.8245, 15000),
    ("Guwahati", 26.1445, 91.7362, 15000),
    ("Mysuru", 12.2958, 76.6394, 14000),
    ("Thiruvananthapuram", 8.5241, 76.9366, 15000),
    ("Visakhapatnam", 17.6868, 83.2185, 16000),
    ("Goa", 15.4909, 73.8278, 28000),
    ("Dehradun", 30.3165, 78.0322, 14000),
]

SIMPLE_HOURS_RE = re.compile(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})")


def _normalize_cuisines(raw_cuisine: str | None) -> list[str]:
    if not raw_cuisine:
        return ["Indian"]
    parts = [p.strip().replace("_", " ") for p in re.split(r"[;,]", raw_cuisine)]
    cleaned = []
    seen = set()
    for p in parts:
        if not p:
            continue
        title = p.title()[:60]
        key = title.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(title)
    return cleaned[:5] if cleaned else ["Indian"]


def _parse_hours(raw_hours: str | None) -> tuple[str | None, str | None]:
    if not raw_hours:
        return None, None
    match = SIMPLE_HOURS_RE.search(raw_hours)
    if not match:
        return None, None
    return match.group(1)[:16], match.group(2)[:16]


def _fetch_city_overpass(city: str, lat: float, lng: float, radius: int) -> list[dict[str, Any]]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", city.lower()).strip("_")
    cache_path = CACHE_DIR / f"{slug}.json"
    if cache_path.exists() and cache_path.stat().st_size > 20:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return list(data.get("elements", []))

    query = (
        f"[out:json][timeout:45];"
        f'node["amenity"~"^(restaurant|cafe|fast_food)$"]["name"](around:{radius},{lat},{lng});'
        f"out body;"
    )
    headers = {
        "User-Agent": "TwiggyV1CatalogEnricher/1.0 (contact: dev@twiggy.local)",
        "Accept": "application/json",
    }

    last_err: Exception | None = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            with httpx.Client(timeout=60.0, headers=headers) as client:
                resp = client.get(endpoint, params={"data": query})
                resp.raise_for_status()
                ctype = resp.headers.get("content-type", "").lower()
                if "json" not in ctype:
                    raise ValueError(f"Non-JSON response ({ctype}) from {endpoint}")
                payload = resp.json()
                cache_path.write_text(json.dumps(payload), encoding="utf-8")
                return list(payload.get("elements", []))
        except Exception as exc:
            last_err = exc
            time.sleep(2.0)

    print(f"  [WARN] Failed to fetch {city}: {last_err}")
    return []


def _to_restaurant_row(elem: dict[str, Any], city: str) -> dict[str, Any] | None:
    tags = elem.get("tags") or {}
    name = str(tags.get("name") or "").strip()
    if not name:
        return None

    lat = elem.get("lat")
    lon = elem.get("lon")
    if lat is None or lon is None:
        return None
    lat_f = float(lat)
    lon_f = float(lon)
    if not (6.0 <= lat_f <= 38.0 and 68.0 <= lon_f <= 98.0):
        return None

    elem_type = str(elem.get("type", "node"))
    osm_id = elem.get("id")
    ext_id = f"osm_{elem_type}_{osm_id}"[:100]

    area = (
        str(
            tags.get("addr:suburb")
            or tags.get("addr:neighbourhood")
            or tags.get("addr:district")
            or tags.get("addr:street")
            or ""
        ).strip()[:120]
        or None
    )
    cuisines = _normalize_cuisines(tags.get("cuisine"))
    opens_at, closes_at = _parse_hours(tags.get("opening_hours"))
    is_veg_only = str(tags.get("diet:vegetarian", "")).lower() == "only"

    desc_parts = [f"{', '.join(cuisines)} eatery in {area + ', ' if area else ''}{city}."]
    if tags.get("opening_hours"):
        desc_parts.append(f"Hours (OSM): {str(tags['opening_hours'])[:120]}.")
    desc_parts.append("Source: OpenStreetMap contributors (ODbL). Rating/price not verified.")

    return {
        "external_id": ext_id,
        "name": name[:200],
        "description": " ".join(desc_parts),
        "cuisines": cuisines,
        "city": city,
        "area": area,
        "latitude": lat_f,
        "longitude": lon_f,
        "rating": 0.0,
        "avg_prep_time_minutes": 25,
        "price_for_two_paise": 0,
        "price_band": None,
        "is_open": True,
        "is_veg_only": is_veg_only,
        "is_jain_friendly": str(tags.get("diet:jain", "")).lower() in ("yes", "only"),
        "opens_at": opens_at,
        "closes_at": closes_at,
        "data_source": DATA_SOURCE,
        "verification_status": VERIFICATION_STATUS,
    }


async def run(target_total: int, sleep_seconds: float) -> None:
    session_factory = get_session_factory()
    async with session_factory() as session:
        existing_pairs = {
            (r[0].strip().lower(), r[1].strip().lower())
            for r in (await session.execute(select(Restaurant.name, Restaurant.city))).all()
        }
        start_count = len(existing_pairs)

    total_inserted = 0
    total_seen = 0
    total_deduped = 0

    for city, lat, lng, radius in INDIAN_CITIES:
        if start_count + total_inserted >= target_total:
            print(f"Reached target total ({target_total}). Stopping.")
            break

        elements = _fetch_city_overpass(city, lat, lng, radius)
        rows: list[dict[str, Any]] = []
        for elem in elements:
            total_seen += 1
            row = _to_restaurant_row(elem, city)
            if row is None:
                continue
            key = (row["name"].lower(), row["city"].lower())
            if key in existing_pairs:
                total_deduped += 1
                continue
            existing_pairs.add(key)
            rows.append(row)

        city_inserted = 0
        if rows:
            async with session_factory() as session:
                for start in range(0, len(rows), 500):
                    chunk = rows[start : start + 500]
                    stmt = (
                        pg_insert(Restaurant)
                        .values(chunk)
                        .on_conflict_do_nothing(index_elements=["external_id"])
                    )
                    res = await session.execute(stmt)
                    city_inserted += int(res.rowcount or 0)
                await session.commit()

        total_inserted += city_inserted
        print(
            f"  [{city}] fetched={len(elements)} new_rows={len(rows)} "
            f"inserted={city_inserted} running_total={start_count + total_inserted}"
        )
        time.sleep(sleep_seconds)

    await dispose_engine()
    print(
        f"DONE OSM import: seen={total_seen}, deduped={total_deduped}, "
        f"inserted={total_inserted}, est_total_restaurants={start_count + total_inserted}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Import real India restaurants from OSM Overpass")
    parser.add_argument("--target", type=int, default=21500, help="Stop once total reaches target")
    parser.add_argument("--sleep", type=float, default=1.2, help="Sleep seconds between cities")
    args = parser.parse_args()
    asyncio.run(run(target_total=args.target, sleep_seconds=args.sleep))


if __name__ == "__main__":
    main()
