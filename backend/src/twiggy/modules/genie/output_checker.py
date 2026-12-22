"""Deterministic post-processing output checker to catch hallucinated prices.

Compares every rupee amount (₹... / Rs. ...) mentioned in an LLM reply against
the actual numeric values returned by tools in the same turn. Blocks or flags
unverified claims instead of letting invented prices reach the user.

Author: Aayush Dubey
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Matches ₹250, ₹1,200, ₹180.50, Rs. 250, INR 300
_PRICE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

# Matches leaked raw LLM tool-call blocks or orphaned JSON tool calls ending in </tool_call>
_TOOL_CALL_BLOCK_RE = re.compile(
    r"<tool_call>.*?</tool_call>|(?:\w+\s*)?\{[^{}]*\"name\"\s*:\s*\"[^\"]+\"[^{}]*\"arguments\"\s*:\s*\{[^{}]*\}[^{}]*\}\s*</tool_call>|</?tool_call>",
    re.IGNORECASE | re.DOTALL,
)


def strip_raw_tool_markup(reply: str, *, has_cards: bool = False) -> str:
    """Remove leaked raw `<tool_call>` XML/JSON markup from model output."""
    cleaned = _TOOL_CALL_BLOCK_RE.sub("", reply).strip()
    if not cleaned and has_cards:
        return "Here are the matching results from our menu."
    return cleaned


@dataclass(frozen=True)
class OutputCheckResult:
    """Result of verifying an assistant reply against tool outputs."""

    is_grounded: bool
    unverified_prices_inr: list[int] = field(default_factory=list)
    safe_reply: str = ""


def _collect_allowed_prices_inr(payload: Any, out: set[int]) -> None:
    """Recursively gather valid INR values from paise/rupee fields in tool outputs."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            key_l = str(key).lower()
            if key_l.endswith("_paise") and isinstance(value, (int, float)):
                out.add(round(value / 100))
                out.add(int(value // 100))
            elif key_l in {"price", "total", "subtotal", "budget"} and isinstance(
                value, (int, float)
            ):
                out.add(round(value))
            _collect_allowed_prices_inr(value, out)
    elif isinstance(payload, list):
        for item in payload:
            _collect_allowed_prices_inr(item, out)


def _extract_prices_from_text(text: str) -> list[int]:
    """Extract rounded INR values mentioned in text (e.g. '₹200', 'Rs. 150')."""
    values: list[int] = []
    for match in _PRICE_RE.finditer(text):
        raw = match.group(1).replace(",", "")
        try:
            values.append(round(float(raw)))
        except ValueError:
            continue
    return values


def _is_price_allowed(price: int, allowed_inr: set[int]) -> bool:
    """Allow exact match or ±1 INR rounding difference against verified values."""
    return price in allowed_inr or (price - 1) in allowed_inr or (price + 1) in allowed_inr


def verify_reply_prices(
    reply: str,
    tool_outputs: list[Any],
    *,
    extra_allowed_text: str = "",
    has_cards: bool = True,
    fallback_message: str | None = None,
) -> OutputCheckResult:
    """Verify every currency amount in `reply` exists in `tool_outputs` or user context."""
    allowed_inr: set[int] = set()
    for output in tool_outputs:
        _collect_allowed_prices_inr(output, allowed_inr)
    if extra_allowed_text:
        allowed_inr.update(_extract_prices_from_text(extra_allowed_text))

    found_prices = _extract_prices_from_text(reply)
    if not found_prices:
        return OutputCheckResult(is_grounded=True, safe_reply=reply)

    unverified = [p for p in found_prices if not _is_price_allowed(p, allowed_inr)]
    if not unverified:
        return OutputCheckResult(is_grounded=True, safe_reply=reply)

    if fallback_message is not None:
        safe = fallback_message
    elif has_cards:
        safe = (
            "Here are the verified results from our menu. "
            "Please refer to the cards for exact prices."
        )
    else:
        # Redact only the unverified currency tokens instead of wiping the whole answer.
        def _redact(match: re.Match[str]) -> str:
            raw = match.group(1).replace(",", "")
            try:
                val = round(float(raw))
            except ValueError:
                return match.group(0)
            return match.group(0) if _is_price_allowed(val, allowed_inr) else "(price unverified)"

        safe = _PRICE_RE.sub(_redact, reply)

    return OutputCheckResult(
        is_grounded=False,
        unverified_prices_inr=sorted(set(unverified)),
        safe_reply=safe,
    )


def verify_reply_order_status(reply: str, tool_outputs: list[Any]) -> str:
    """Catch contradictory order-status claims when `track_order` returned a real status."""
    latest_status: str | None = None
    for output in reversed(tool_outputs):
        if isinstance(output, dict) and isinstance(output.get("status"), str):
            candidate = output["status"].upper()
            if candidate in {
                "PLACED",
                "ACCEPTED",
                "PREPARING",
                "OUT_FOR_DELIVERY",
                "DELIVERED",
                "CANCELLED",
            }:
                latest_status = candidate
                break

    if not latest_status:
        return reply

    lower = reply.lower()
    contradictions = {
        "PLACED": [
            "out for delivery",
            "on the way",
            "picked up",
            "has been delivered",
            "already been delivered",
            "is delivered",
            "already delivered",
            "was delivered",
        ],
        "ACCEPTED": [
            "out for delivery",
            "on the way",
            "picked up",
            "has been delivered",
            "already been delivered",
            "is delivered",
            "already delivered",
            "was delivered",
        ],
        "PREPARING": [
            "out for delivery",
            "on the way",
            "picked up",
            "has been delivered",
            "already been delivered",
            "is delivered",
            "already delivered",
            "was delivered",
        ],
        "OUT_FOR_DELIVERY": [
            "has been delivered",
            "already been delivered",
            "is delivered",
            "already delivered",
            "was delivered",
            "still preparing",
            "being prepared",
        ],
        "CANCELLED": [
            "out for delivery",
            "is preparing",
            "being prepared",
            "has been delivered",
            "already been delivered",
            "is delivered",
            "already delivered",
        ],
    }
    bad_phrases = contradictions.get(latest_status, [])
    if any(phrase in lower for phrase in bad_phrases):
        pretty = latest_status.replace("_", " ").title()
        return f"Your order status is currently **{pretty}**. Check the card below for details."
    return reply
