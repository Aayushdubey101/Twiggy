"""Deterministic dietary restriction validator."""

from twiggy.core.exceptions import GuardrailViolationError
from twiggy.database.models.menu_item import MenuItem
from twiggy.modules.catalog.menu_service import is_dish_safe_for_diet


def validate_diet(item: MenuItem, user_diet: str) -> None:
    """Raise GuardrailViolationError if a dish violates the user's diet."""
    if not is_dish_safe_for_diet(item, user_diet):
        raise GuardrailViolationError(
            f"Dish '{item.name}' ({item.diet_type}) violates your "
            f"'{user_diet}' dietary preference.",
            code="diet_violation",
            details={"dish_id": str(item.id), "user_diet": user_diet, "dish_diet": item.diet_type},
        )
