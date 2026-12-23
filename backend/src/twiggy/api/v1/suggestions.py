"""Contextual food suggestions based on IST time-of-day and live city weather."""

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, Query

from twiggy.integrations.redis import get_redis_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/suggestions", tags=["suggestions"])

CITY_COORDS: dict[str, tuple[float, float]] = {
    "prayagraj": (25.4358, 81.8463),
    "lucknow": (26.8467, 80.9462),
    "kanpur": (26.4499, 80.3319),
    "varanasi": (25.3176, 82.9739),
    "noida": (28.5355, 77.3910),
    "delhi": (28.6139, 77.2090),
    "jaipur": (26.9124, 75.7873),
    "mumbai": (19.0760, 72.8777),
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "chandigarh": (30.7333, 76.7794),
    "indore": (22.7196, 75.8577),
    "bhopal": (23.2599, 77.4126),
    "patna": (25.5941, 85.1376),
}


def _ist_slot(hour: int) -> tuple[str, list[str]]:
    if 5 <= hour < 11:
        return "Breakfast", ["Dosa", "Poha", "Chai"]
    if 11 <= hour < 16:
        return "Lunch", ["Thali", "Biryani", "Paneer"]
    if 16 <= hour < 19:
        return "Evening Cravings", ["Chaat", "Coffee", "Samosa"]
    if 19 <= hour < 23:
        return "Dinner", ["Paneer", "Biryani", "Dal"]
    return "Late Night", ["Noodles", "Pizza", "Cold Coffee"]


async def _fetch_weather(city: str) -> dict[str, Any] | None:
    coords = CITY_COORDS.get(city.strip().lower())
    if coords is None:
        return None
    cache_key = f"twiggy:weather:{city.strip().lower()}"
    try:
        cached = await get_redis_client().get(cache_key)
        if cached:
            return json.loads(cached)  # type: ignore[no-any-return]
    except Exception:
        pass

    lat, lng = coords
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lng}&current=temperature_2m,precipitation,weather_code"
    )
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(url)
        if resp.status_code != 200:
            return None
        current = resp.json().get("current") or {}
        weather = {
            "temperature_c": current.get("temperature_2m"),
            "precipitation_mm": current.get("precipitation", 0.0),
            "weather_code": current.get("weather_code"),
        }
        try:
            await get_redis_client().setex(cache_key, 900, json.dumps(weather))
        except Exception:
            pass
        return weather
    except Exception:
        logger.debug("Weather lookup skipped for %s", city, exc_info=True)
        return None


@router.get("/contextual")
async def contextual_suggestions(
    city: str = Query(default="Prayagraj", max_length=100),
) -> dict[str, Any]:
    """Return time-of-day and weather-aware food suggestion chips."""
    ist_now = datetime.now(UTC) + timedelta(hours=5, minutes=30)
    slot_label, queries = _ist_slot(ist_now.hour)
    weather = await _fetch_weather(city)

    weather_note: str | None = None
    if weather is not None:
        temp = weather.get("temperature_c")
        precip = float(weather.get("precipitation_mm") or 0.0)
        if precip > 0.2:
            weather_note = f"Rainy in {city} ({temp}°C), great for chai & warm snacks."
            queries = ["Chai", "Chaat", "Samosa"]
        elif isinstance(temp, (int, float)) and temp >= 32:
            weather_note = f"Warm in {city} ({temp}°C), cool down with shakes & lassi."
            queries = ["Lassi", "Cold Coffee", "Ice Cream"]
        elif isinstance(temp, (int, float)) and temp <= 16:
            weather_note = f"Chilly in {city} ({temp}°C), cozy up with hot comfort food."
            queries = ["Paneer", "Soup", "Chai"]
        elif isinstance(temp, (int, float)):
            weather_note = f"{temp}°C in {city}"

    return {
        "city": city,
        "time_slot": slot_label,
        "weather_note": weather_note,
        "suggested_queries": queries,
    }
