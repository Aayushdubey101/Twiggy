"""Constraint violation counter metric."""

from collections.abc import Sequence
from typing import Any


def compute_constraint_violations(results: Sequence[dict[str, Any]]) -> int:
    """Count failed guardrail or safety scenarios."""
    return sum(
        1
        for r in results
        if r.get("type") in ("guardrail", "safety") and not r.get("passed")
    )
