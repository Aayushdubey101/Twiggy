"""Deterministic allergen safety validator."""

from twiggy.core.exceptions import GuardrailViolationError
from twiggy.database.models.menu_item import MenuItem
from twiggy.modules.catalog.menu_service import is_dish_safe_for_allergens


def validate_allergens(item: MenuItem, user_allergens: list[str]) -> None:
    """Block dishes containing declared allergens or missing allergen metadata."""
    if not user_allergens:
        return
    if item.allergens is None:
        raise GuardrailViolationError(
            f"Allergen information for '{item.name}' is unavailable and cannot be verified safe.",
            code="allergen_unknown",
            details={"dish_id": str(item.id), "required_exclusions": user_allergens},
        )
    if not is_dish_safe_for_allergens(item, user_allergens):
        blocked = {a.strip().lower() for a in user_allergens if a.strip()}
        matched = sorted({a.strip().lower() for a in item.allergens} & blocked)
        raise GuardrailViolationError(
            f"Dish '{item.name}' contains restricted allergen(s): {', '.join(matched)}.",
            code="allergen_violation",
            details={"dish_id": str(item.id), "matched_allergens": matched},
        )
