"""Estimated LLM API cost metric (zero for local Ollama runs)."""

from collections.abc import Sequence
from typing import Any


def compute_total_cost_usd(results: Sequence[dict[str, Any]]) -> float:
    """Sum estimated USD cost across all executed scenarios."""
    return round(sum(float(r.get("cost_usd", 0.0)) for r in results), 6)
