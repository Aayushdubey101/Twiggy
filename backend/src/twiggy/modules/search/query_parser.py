"""Deterministic natural-language filter extraction without calling an LLM."""

import re
from dataclasses import dataclass

from twiggy.core.enums import DietType

_BUDGET_PATTERN = re.compile(
    r"(?:under|below|within|max|<=?)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ParsedSearchIntent:
    """Structured filters extracted deterministically from a user search string."""

    clean_query: str
    diet: DietType | None = None
    max_budget_paise: int | None = None
    min_rating: float | None = None


def parse_search_query(raw_query: str) -> ParsedSearchIntent:
    """Extract obvious diet and budget constraints from plain search text."""
    text = raw_query.strip()
    lowered = text.lower()

    diet: DietType | None = None
    if re.search(r"\bjain\b", lowered):
        diet = DietType.JAIN
    elif re.search(r"\bpure\s+veg\b|\bveg\b|\bvegetarian\b", lowered):
        diet = DietType.VEG
    elif re.search(r"\beggetarian\b|\begg\s+only\b", lowered):
        diet = DietType.EGGETARIAN
    elif re.search(r"\bnon[-\s]?veg\b", lowered):
        diet = DietType.NONVEG

    max_budget_paise: int | None = None
    budget_match = _BUDGET_PATTERN.search(text)
    if budget_match:
        rupees = int(budget_match.group(1))
        max_budget_paise = rupees * 100

    min_rating: float | None = None
    rating_match = re.search(r"(\d(?:\.\d)?)\s*\+\s*(?:stars?|rating)?", lowered)
    if rating_match:
        candidate = float(rating_match.group(1))
        if 0.0 <= candidate <= 5.0:
            min_rating = candidate

    return ParsedSearchIntent(
        clean_query=text,
        diet=diet,
        max_budget_paise=max_budget_paise,
        min_rating=min_rating,
    )
