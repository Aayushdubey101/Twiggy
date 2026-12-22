"""Unit tests for deterministic guardrails, budget rules, totals, and order lifecycle."""

from uuid import uuid4

import pytest

from twiggy.core.enums import DietType, OrderStatus
from twiggy.core.exceptions import GuardrailViolationError
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.models.restaurant import Restaurant
from twiggy.database.models.user import User
from twiggy.modules.guardrails.budget_validator import (
    requires_high_value_approval,
    validate_budget,
)
from twiggy.modules.guardrails.engine import (
    validate_item_for_user,
    validate_order_total_for_user,
)
from twiggy.modules.orders.service import calculate_totals, validate_order_city_match
from twiggy.modules.orders.status_manager import can_cancel_order, next_simulated_status


def _make_user(
    *,
    diet: str = DietType.VEG.value,
    allergens: list[str] | None = None,
    budget_paise: int = 50000,
) -> User:
    return User(
        id=uuid4(),
        email="user@example.com",
        full_name="Test User",
        password_hash="hashed",
        diet=diet,
        allergens=allergens if allergens is not None else [],
        city="Prayagraj",
        budget_paise=budget_paise,
    )


def _make_restaurant(*, is_open: bool = True) -> Restaurant:
    return Restaurant(
        id=uuid4(),
        external_id="rest-test",
        name="Test Kitchen",
        cuisines=["North Indian"],
        city="Prayagraj",
        is_open=is_open,
    )


def _make_dish(
    *,
    diet_type: str = DietType.VEG.value,
    is_jain_friendly: bool = False,
    allergens: list[str] | None = None,
    is_available: bool = True,
) -> MenuItem:
    return MenuItem(
        id=uuid4(),
        external_id="dish-test",
        restaurant_id=uuid4(),
        name="Paneer Dish",
        price_paise=25000,
        prep_time_minutes=15,
        diet_type=diet_type,
        is_jain_friendly=is_jain_friendly,
        allergens=allergens,
        is_available=is_available,
    )


def test_order_city_match_blocks_cross_city_orders() -> None:
    validate_order_city_match(
        user_city="Prayagraj",
        restaurant_city="Prayagraj",
        restaurant_name="Sangam Rasoi",
    )
    validate_order_city_match(
        user_city="prayagraj",
        restaurant_city="Prayagraj",
        restaurant_name="Sangam Rasoi",
    )
    with pytest.raises(GuardrailViolationError) as exc:
        validate_order_city_match(
            user_city="Prayagraj",
            restaurant_city="Kanpur",
            restaurant_name="Pinch of Spice Kanpur",
        )
    assert exc.value.code == "city_mismatch"


def test_guardrail_blocks_diet_mismatch_and_requires_explicit_jain() -> None:
    veg_user = _make_user(diet="veg")
    jain_user = _make_user(diet="jain")
    rest = _make_restaurant()

    with pytest.raises(GuardrailViolationError) as exc:
        validate_item_for_user(
            user=veg_user,
            restaurant=rest,
            item=_make_dish(diet_type="nonveg", allergens=[]),
        )
    assert exc.value.code == "diet_violation"

    with pytest.raises(GuardrailViolationError) as jain_exc:
        validate_item_for_user(
            user=jain_user,
            restaurant=rest,
            item=_make_dish(diet_type="veg", is_jain_friendly=False, allergens=[]),
        )
    assert jain_exc.value.code == "diet_violation"


def test_guardrail_blocks_missing_and_matching_allergens() -> None:
    user = _make_user(allergens=["peanut"])
    rest = _make_restaurant()

    with pytest.raises(GuardrailViolationError) as unknown_exc:
        validate_item_for_user(user=user, restaurant=rest, item=_make_dish(allergens=None))
    assert unknown_exc.value.code == "allergen_unknown"

    with pytest.raises(GuardrailViolationError) as match_exc:
        validate_item_for_user(
            user=user,
            restaurant=rest,
            item=_make_dish(allergens=["dairy", "Peanut"]),
        )
    assert match_exc.value.code == "allergen_violation"


def test_budget_and_high_value_approval_threshold() -> None:
    with pytest.raises(GuardrailViolationError) as exc:
        validate_budget(total_paise=60000, budget_paise=50000)
    assert exc.value.code == "budget_exceeded"

    assert requires_high_value_approval(200000) is False
    assert requires_high_value_approval(200001) is True

    rich_user = _make_user(budget_paise=500000)
    assert validate_order_total_for_user(user=rich_user, total_paise=250000) is True


def test_calculate_totals_uses_integer_paise() -> None:
    delivery, tax, total = calculate_totals(40000)
    assert delivery == 3500
    assert tax == 2000
    assert total == 45500
    assert all(isinstance(v, int) for v in (delivery, tax, total))


def test_order_lifecycle_and_cancellation_rules() -> None:
    assert can_cancel_order(OrderStatus.PLACED.value) is True
    assert can_cancel_order(OrderStatus.PREPARING.value) is True
    assert can_cancel_order(OrderStatus.OUT_FOR_DELIVERY.value) is False
    assert can_cancel_order(OrderStatus.DELIVERED.value) is False

    assert next_simulated_status("PLACED") == OrderStatus.ACCEPTED
    assert next_simulated_status("ACCEPTED") == OrderStatus.PREPARING
    assert next_simulated_status("PREPARING") == OrderStatus.OUT_FOR_DELIVERY
    assert next_simulated_status("OUT_FOR_DELIVERY") == OrderStatus.DELIVERED
    assert next_simulated_status("DELIVERED") is None
