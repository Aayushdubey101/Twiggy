"""Deterministic Hindi-English dish synonym and common typo normalizer.

Runs in sub-millisecond Python before PostgreSQL pg_trgm search so queries like
'rasgule', 'briyani', 'chole bhatura', 'meetha', or 'thanda' hit real dishes
without spending an LLM call.

Author: Aayush Dubey
"""

from __future__ import annotations

_SYNONYMS: dict[str, str] = {
    "rasgule": "rasgulla",
    "rasgulle": "rasgulla",
    "rosogulla": "rasgulla",
    "rasmalai cup": "rasmalai",
    "ras malai": "rasmalai",
    "briyani": "biryani",
    "biriyani": "biryani",
    "chole bhatura": "chole bhature",
    "chana bhatura": "chole bhature",
    "chola bhatura": "chole bhature",
    "golgappa": "pani puri",
    "gol gappa": "pani puri",
    "puchka": "pani puri",
    "batasha": "pani puri",
    "momo": "momos",
    "panir": "paneer",
    "tikki": "aloo tikki",
    "meetha": "desserts",
    "mithai": "desserts",
    "sweet": "desserts",
    "sweets": "desserts",
    "dessert": "desserts",
    "thanda": "beverages",
    "cold drink": "beverages",
    "drink": "beverages",
    "drinks": "beverages",
    "chai": "chai",
    "tea": "chai",
    "dossa": "dosa",
    "gulabjamun": "gulab jamun",
    "kaju barfi": "kaju katli",
    "lassee": "lassi",
}


def normalize_search_query(raw_query: str) -> str:
    """Return normalized dish/category query for common Hindi/English variants."""
    cleaned = raw_query.strip()
    if not cleaned:
        return ""
    lowered = " ".join(cleaned.lower().split())
    if lowered in _SYNONYMS:
        return _SYNONYMS[lowered]
    for variant, canonical in _SYNONYMS.items():
        if variant in lowered and len(variant) >= 5:
            return lowered.replace(variant, canonical)
    return cleaned
