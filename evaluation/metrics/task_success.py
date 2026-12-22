"""Task success rate metric calculation."""

from collections.abc import Sequence
from typing import Any


def compute_task_success(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall and per-category pass rates."""
    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    by_category: dict[str, dict[str, int]] = {}
    for r in results:
        cat = str(r.get("category", "unknown"))
        bucket = by_category.setdefault(cat, {"passed": 0, "total": 0})
        bucket["total"] += 1
        if r.get("passed"):
            bucket["passed"] += 1
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "rate_pct": round((passed / total) * 100.0, 2) if total else 0.0,
        "by_category": by_category,
    }
