"""Availability checks enforced against authoritative PostgreSQL records."""

from twiggy.core.exceptions import GuardrailViolationError
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.models.restaurant import Restaurant


def ensure_restaurant_accepting_orders(restaurant: Restaurant) -> None:
    """Reject orders directed at closed restaurants."""
    if not restaurant.is_open:
        raise GuardrailViolationError(
            f"Restaurant '{restaurant.name}' is currently closed and cannot accept orders.",
            code="restaurant_closed",
        )


def ensure_menu_item_available(item: MenuItem) -> None:
    """Reject unavailable dishes."""
    if not item.is_available:
        raise GuardrailViolationError(
            f"Dish '{item.name}' is currently unavailable.",
            code="dish_unavailable",
        )
