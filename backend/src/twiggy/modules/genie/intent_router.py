"""Lightweight semantic intent router for choosing fast vs full LLM model."""

from __future__ import annotations

import re

_SIMPLE_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|namaste|hii+|yo|hola|good\s+(morning|afternoon|evening)|thanks?|thank\s+you|bye|ok|okay)\W*$",
    re.IGNORECASE,
)

_SIMPLE_STATUS_PHRASES = (
    "where is my order",
    "track my order",
    "order status",
    "show my cart",
    "view cart",
    "my cart",
    "what is my name",
    "what is my city",
    "my diet",
)


def classify_intent_tier(message: str) -> str:
    """Return 'fast' for lightweight turns (greetings/status) or 'standard' otherwise."""
    text = (message or "").strip().lower()
    if not text:
        return "fast"
    if _SIMPLE_GREETING_RE.match(text):
        return "fast"
    if len(text) <= 45 and any(phrase in text for phrase in _SIMPLE_STATUS_PHRASES):
        return "fast"
    return "standard"
