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

# Matches ₹250, ₹1,200, ₹180.50, Rs. 250, INR 300 (word-bounded to avoid matching 'stars')
_PRICE_RE = re.compile(
    r"(?:₹|\brs\.?|\binr\b)\s*(\d[\d,]*(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

# Matches leaked raw LLM tool-call blocks, including orphaned JSON tool calls without </tool_call>
_TOOL_CALL_BLOCK_RE = re.compile(
    r"<tool_call>.*?</tool_call>|(?:\w+\s*)?\{[^{}]*\"name\"\s*:\s*\"[^\"]+\"[^{}]*\"arguments\"\s*:\s*\{[^{}]*\}[^{}]*\}(?:\s*</tool_call>)?|</?tool_call>",
    re.IGNORECASE | re.DOTALL,
)


def extract_leaked_tool_call(reply: str) -> tuple[str, dict[str, Any]] | None:
    """Detect a leaked raw JSON tool call (`{"name": ..., "arguments": {...}}`) in text."""
    import json

    match = re.search(
        r"\{[^{}]*\"name\"\s*:\s*\"([a-z_]+)\"[^{}]*\"arguments\"\s*:\s*(\{[^{}]*\})[^{}]*\}",
        reply,
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    tool_name = match.group(1)
    try:
        args = json.loads(match.group(2))
        if isinstance(args, dict):
            return tool_name, args
    except (ValueError, TypeError):
        return None
    return None


def strip_raw_tool_markup(reply: str, *, has_cards: bool = False) -> str:
    """Remove leaked raw `<tool_call>` XML/JSON markup from model output."""
    cleaned = _TOOL_CALL_BLOCK_RE.sub("", reply).strip()
    if not cleaned:
        if has_cards:
            return "Here are the matching results from our menu."
        return "I could not complete that lookup right now. Please try rephrasing your request."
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
        d_fee = payload.get("delivery_fee_paise")
        tax = payload.get("tax_paise")
        if isinstance(d_fee, (int, float)) and isinstance(tax, (int, float)):
            out.add(round((d_fee + tax) / 100))
            out.add(int((d_fee + tax) // 100))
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
    else:
        # Redact only the unverified currency tokens so helpful names/cards stay intact.
        def _redact(match: re.Match[str]) -> str:
            raw = match.group(1).replace(",", "")
            try:
                val = round(float(raw))
            except ValueError:
                return match.group(0)
            return match.group(0) if _is_price_allowed(val, allowed_inr) else "(price unverified)"

        safe = _PRICE_RE.sub(_redact, reply)
        safe = re.sub(r"\(\s*\(price unverified\)\s*([–—-])\s*\(price unverified\)\s*\)", r"(price unverified\1price unverified)", safe)
        safe = re.sub(r"\(\s*\(price unverified\)\s*\)", "(price unverified)", safe)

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


_RATING_RE = re.compile(r"\b([0-5](?:\.\d{1,2})?)\s*(?:★|stars?|/5)\b", re.IGNORECASE)


def _collect_allowed_ratings(payload: Any, out: set[float]) -> None:
    if isinstance(payload, dict):
        d_fee = payload.get("delivery_fee_paise")
        tax = payload.get("tax_paise")
        if isinstance(d_fee, (int, float)) and isinstance(tax, (int, float)):
            out.add(round((d_fee + tax) / 100))
            out.add(int((d_fee + tax) // 100))
        for key, value in payload.items():
            if str(key).lower() in {"rating", "restaurant_rating"} and isinstance(
                value, (int, float)
            ):
                out.add(round(float(value), 1))
            _collect_allowed_ratings(value, out)
    elif isinstance(payload, list):
        for item in payload:
            _collect_allowed_ratings(item, out)


def verify_reply_ratings(
    reply: str,
    tool_outputs: list[Any],
    *,
    extra_allowed_text: str = "",
) -> tuple[str, list[float]]:
    """Redact rating claims (e.g. '4.9 stars') absent from current-turn tool outputs."""
    allowed: set[float] = set()
    for output in tool_outputs:
        _collect_allowed_ratings(output, allowed)
    if extra_allowed_text:
        for match in _RATING_RE.finditer(extra_allowed_text):
            allowed.add(round(float(match.group(1)), 1))

    unverified: list[float] = []

    def _check(match: re.Match[str]) -> str:
        val = round(float(match.group(1)), 1)
        if any(abs(val - a) <= 0.15 for a in allowed):
            return match.group(0)
        unverified.append(val)
        return "(rating unverified)"

    cleaned = _RATING_RE.sub(_check, reply)
    cleaned = re.sub(r"\(\s*\(rating unverified\)\s*\)", "(rating unverified)", cleaned)
    return cleaned, sorted(set(unverified))
