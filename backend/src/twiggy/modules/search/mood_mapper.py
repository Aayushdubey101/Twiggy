"""Deterministic Hinglish/English mood & slang mapper for food discovery.

Maps casual expressions like "meetha khane ka mann hai", "kuch chatpata lao",
or "bhookh lagi hai tagdi" into real dish seed terms so Genie never hits a
dead-end "not found" on natural conversational slang. Zero extra infra needed.
"""

from __future__ import annotations

import re

# Ordered from most specific mood/slang patterns to broader meal moods.
_MOOD_RULES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    # Sweet / dessert
    (
        ("meetha", "mitha", "mithai", "sweet", "dessert", "sugar craving", "kuch meetha"),
        ("rasmalai", "gulab jamun", "rasgulla", "kheer", "jalebi", "halwa"),
    ),
    # Spicy / tangy / chatpata
    (
        ("chatpata", "teekha", "tikha", "spicy", "tangy", "chaat", "street food", "masaledar"),
        ("pani puri", "chole bhature", "samosa", "dahi bhalla", "pav bhaji"),
    ),
    # Heavy / hungry / filling
    (
        ("tagdi bhookh", "bhookh lagi", "bhukh", "pet bhar", "heavy meal", "filling", "feast"),
        ("thali", "biryani", "paneer", "dal makhani", "paratha"),
    ),
    # Light / healthy
    (
        ("halka", "light", "healthy", "diet", "low cal", "fit", "clean eating", "simple food"),
        ("idli", "dosa", "khichdi", "dal", "salad", "poha"),
    ),
    # Rainy / cozy / hot snack
    (
        ("baarish", "barish", "rain", "rainy", "garam", "cozy", "chai time", "evening snack"),
        ("pakora", "samosa", "chai", "paratha", "soup"),
    ),
    # Cold / refreshing
    (
        ("thanda", "cold", "refreshing", "cooling", "summer", "drink", "beverage", "piyun", "peena"),
        ("lassi", "cold coffee", "shake", "juice", "chaas", "mojito"),
    ),
    # Breakfast / nashta
    (
        ("nashta", "nashtaa", "breakfast", "subah", "morning"),
        ("paratha", "poha", "idli", "dosa", "chole bhature"),
    ),
    # Comfort / homestyle
    (
        ("ghar jaisa", "homestyle", "comfort", "maa ke haath", "simple ghar"),
        ("dal", "khichdi", "thali", "roti", "sabzi"),
    ),
    # Late night craving
    (
        ("late night", "raat", "midnight", "movie snack", "munchies"),
        ("pizza", "burger", "fries", "maggi", "roll", "sandwich"),
    ),
)


def match_mood_dish_terms(text: str) -> list[str]:
    """Return ordered dish seed terms matching any mood/slang phrase in `text`."""
    lower = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not lower:
        return []

    matched: list[str] = []
    seen: set[str] = set()
    for triggers, dishes in _MOOD_RULES:
        if any(trigger in lower for trigger in triggers):
            for dish in dishes:
                if dish not in seen:
                    seen.add(dish)
                    matched.append(dish)
    return matched


def is_mood_or_slang_query(text: str) -> bool:
    """Return True if `text` matches a known mood/slang food craving."""
    return bool(match_mood_dish_terms(text))
