"""Unit tests for query parsing, ETA calculation, and catalog safety filtering."""

from uuid import uuid4

import pytest

from twiggy.core.enums import DietType
from twiggy.core.exceptions import GuardrailViolationError
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.models.restaurant import Restaurant
from twiggy.modules.catalog.availability_service import (
    ensure_menu_item_available,
    ensure_restaurant_accepting_orders,
)
from twiggy.modules.catalog.menu_service import (
    is_dish_safe_for_allergens,
    is_dish_safe_for_diet,
)
from twiggy.modules.search.eta_calculator import estimate_delivery_minutes, haversine_distance_km
from twiggy.modules.search.query_parser import parse_search_query


def _sample_dish(
    *,
    diet_type: str = DietType.VEG.value,
    is_jain_friendly: bool = False,
    allergens: list[str] | None = None,
    is_available: bool = True,
) -> MenuItem:
    return MenuItem(
        id=uuid4(),
        external_id="dish-1",
        restaurant_id=uuid4(),
        name="Paneer Tikka",
        price_paise=25000,
        prep_time_minutes=15,
        diet_type=diet_type,
        is_jain_friendly=is_jain_friendly,
        allergens=allergens,
        is_available=is_available,
    )


def test_parse_search_query_extracts_diet_budget_and_rating() -> None:
    parsed = parse_search_query("jain thali under ₹400 4.5+ stars")
    assert parsed.diet == DietType.JAIN
    assert parsed.max_budget_paise == 40000
    assert parsed.min_rating == 4.5


def test_eta_calculator_adds_prep_and_travel_time() -> None:
    assert estimate_delivery_minutes(prep_time_minutes=20) == 32
    distance = haversine_distance_km(25.4358, 81.8463, 25.4500, 81.8500)
    assert distance > 1.0
    eta = estimate_delivery_minutes(
        prep_time_minutes=15,
        restaurant_lat=25.4358,
        restaurant_lon=81.8463,
        user_lat=25.4500,
        user_lon=81.8500,
    )
    assert eta >= 20


def test_diet_filter_enforces_strict_compatibility() -> None:
    veg = _sample_dish(diet_type="veg", is_jain_friendly=False)
    jain = _sample_dish(diet_type="veg", is_jain_friendly=True)
    egg = _sample_dish(diet_type="eggetarian")
    nonveg = _sample_dish(diet_type="nonveg")

    assert is_dish_safe_for_diet(veg, "veg") is True
    assert is_dish_safe_for_diet(egg, "veg") is False
    assert is_dish_safe_for_diet(nonveg, "veg") is False

    assert is_dish_safe_for_diet(jain, "jain") is True
    assert is_dish_safe_for_diet(veg, "jain") is False

    assert is_dish_safe_for_diet(egg, "eggetarian") is True
    assert is_dish_safe_for_diet(nonveg, "eggetarian") is False


def test_missing_allergen_metadata_is_not_treated_as_safe() -> None:
    unknown = _sample_dish(allergens=None)
    peanut = _sample_dish(allergens=["Peanut", "Dairy"])
    clean = _sample_dish(allergens=[])

    assert is_dish_safe_for_allergens(unknown, ["peanut"]) is False
    assert is_dish_safe_for_allergens(peanut, ["peanut"]) is False
    assert is_dish_safe_for_allergens(clean, ["peanut"]) is True
    assert is_dish_safe_for_allergens(unknown, []) is True


def test_closed_restaurant_and_unavailable_dish_raise_guardrail_error() -> None:
    closed = Restaurant(
        id=uuid4(),
        external_id="rest-1",
        name="Closed Kitchen",
        cuisines=["Indian"],
        city="Prayagraj",
        is_open=False,
    )
    with pytest.raises(GuardrailViolationError) as exc_info:
        ensure_restaurant_accepting_orders(closed)
    assert exc_info.value.code == "restaurant_closed"

    unavailable = _sample_dish(is_available=False)
    with pytest.raises(GuardrailViolationError) as dish_exc:
        ensure_menu_item_available(unavailable)
    assert dish_exc.value.code == "dish_unavailable"
