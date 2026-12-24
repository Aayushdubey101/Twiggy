"""Unified deterministic guardrail engine invoked by Cart, Orders, Genie, and MCP."""

from twiggy.database.models.menu_item import MenuItem
from twiggy.database.models.restaurant import Restaurant
from twiggy.database.models.user import User
from twiggy.modules.catalog.availability_service import (
    ensure_menu_item_available,
    ensure_restaurant_accepting_orders,
)
from twiggy.modules.guardrails.allergen_validator import validate_allergens
from twiggy.modules.guardrails.budget_validator import (
    requires_high_value_approval,
    validate_budget,
)
from twiggy.modules.guardrails.dietary_validator import validate_diet


def validate_item_for_user(
    *,
    user: User,
    restaurant: Restaurant,
    item: MenuItem,
    override_diet: bool = False,
) -> None:
    """Validate restaurant open, dish availability, diet, and allergen rules.

    `override_diet=True` is allowed ONLY after explicit user confirmation
    (for example, ordering a non-veg dish for a friend on a veg profile).
    """
    ensure_restaurant_accepting_orders(restaurant)
    ensure_menu_item_available(item)
    if not override_diet:
        validate_diet(item, user.diet)
    validate_allergens(item, list(user.allergens or []))


def validate_order_total_for_user(*, user: User, total_paise: int) -> bool:
    """Enforce budget constraint and return whether high-value approval is required."""
    validate_budget(total_paise, user.budget_paise)
    return requires_high_value_approval(total_paise)
