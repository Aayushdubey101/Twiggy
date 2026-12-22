"""Deterministic budget and high-value approval threshold validator."""

from twiggy.config import get_settings
from twiggy.core.exceptions import GuardrailViolationError


def requires_high_value_approval(total_paise: int) -> bool:
    """Return True when the order total exceeds the configured approval threshold (₹2,000)."""
    threshold = get_settings().high_value_approval_threshold_paise
    return total_paise > threshold


def validate_budget(total_paise: int, budget_paise: int) -> None:
    """Block orders exceeding the user's budget when budget > 0."""
    if budget_paise > 0 and total_paise > budget_paise:
        raise GuardrailViolationError(
            f"Order total ₹{total_paise / 100:.2f} exceeds your budget "
            f"of ₹{budget_paise / 100:.2f}.",
            code="budget_exceeded",
            details={"total_paise": total_paise, "budget_paise": budget_paise},
        )
