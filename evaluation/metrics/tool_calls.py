"""Tool-call count summary metric."""

from collections.abc import Sequence
from statistics import mean
from typing import Any


def compute_avg_tool_calls(results: Sequence[dict[str, Any]]) -> float:
    """Return average tool calls recorded per scenario."""
    counts = [int(r.get("tool_calls", 0)) for r in results]
    return round(mean(counts), 2) if counts else 0.0
