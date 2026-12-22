"""Latency summary metric calculation."""

from collections.abc import Sequence
from statistics import mean
from typing import Any


def compute_latency_summary(results: Sequence[dict[str, Any]]) -> dict[str, float]:
    """Return average, min, max, and p95 latency in milliseconds."""
    values = sorted(float(r.get("elapsed_ms", 0.0)) for r in results)
    if not values:
        return {"avg_ms": 0.0, "min_ms": 0.0, "max_ms": 0.0, "p95_ms": 0.0}
    p95_idx = min(len(values) - 1, max(0, int(len(values) * 0.95) - 1))
    return {
        "avg_ms": round(mean(values), 2),
        "min_ms": round(values[0], 2),
        "max_ms": round(values[-1], 2),
        "p95_ms": round(values[p95_idx], 2),
    }
