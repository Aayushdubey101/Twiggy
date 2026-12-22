"""Deterministic same-restaurant dish pairing recommendations.

Suggests complementary dishes (for example: Chaat -> Lassi/Cold Drinks,
Desserts -> Beverages, Main Course -> Breads/Rice, Biryani -> Beverages/Starters)
strictly enforcing diet, allergen, availability, and single-restaurant cart safety.

Author: Aayush Dubey
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.exceptions import NotFoundError
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.repositories.menu_repository import MenuRepository
from twiggy.database.repositories.restaurant_repository import RestaurantRepository
from twiggy.modules.catalog.menu_service import is_dish_safe_for_allergens, is_dish_safe_for_diet
from twiggy.schemas.menu import DishRecommendation, MenuRecommendationsResponse

# Maps dish category -> ordered list of (target_category, pairing_reason)
CATEGORY_PAIRINGS: dict[str, list[tuple[str, str]]] = {
    "chaat": [
        ("beverages", "Cools down spice"),
        ("desserts", "Sweet finish"),
    ],
    "desserts": [
        ("beverages", "Pairs with sweets"),
        ("chaat", "Savory balance"),
    ],
    "main course": [
        ("breads", "Best with gravy"),
        ("rice", "Classic pairing"),
        ("beverages", "Refreshing drink"),
        ("desserts", "Sweet finish"),
    ],
    "biryani": [
        ("beverages", "Refreshing pairing"),
        ("starters", "Great side"),
        ("desserts", "Sweet finish"),
    ],
    "starters": [
        ("beverages", "Pairs with starters"),
        ("main course", "Make it a meal"),
    ],
    "chinese": [
        ("beverages", "Cool drink pairing"),
        ("starters", "Crunchy side"),
        ("desserts", "Sweet finish"),
    ],
    "south indian": [
        ("beverages", "Classic combo"),
        ("desserts", "Sweet finish"),
    ],
    "breads": [
        ("main course", "Pair with curry"),
        ("beverages", "Refreshing drink"),
    ],
    "rice": [
        ("main course", "Pair with gravy"),
        ("beverages", "Refreshing drink"),
    ],
    "thali": [
        ("beverages", "Complete your meal"),
        ("desserts", "Sweet finish"),
    ],
    "combos": [
        ("beverages", "Add a drink"),
        ("desserts", "Sweet finish"),
    ],
    "fast food": [
        ("beverages", "Best with snacks"),
        ("desserts", "Sweet finish"),
    ],
    "beverages": [
        ("chaat", "Snack pairing"),
        ("starters", "Quick bite"),
        ("desserts", "Sweet treat"),
    ],
}

DEFAULT_PAIRINGS: list[tuple[str, str]] = [
    ("beverages", "Popular drink pairing"),
    ("desserts", "Sweet finish"),
    ("starters", "Great side"),
]


class RecommendationService:
    """Computes fast, zero-hallucination same-restaurant pairing suggestions."""

    def __init__(self, session: AsyncSession) -> None:
        self._restaurants = RestaurantRepository(session)
        self._menus = MenuRepository(session)

    async def recommend_for_restaurant(
        self,
        restaurant_id: UUID,
        *,
        dish_ids: list[UUID] | None = None,
        categories: list[str] | None = None,
        diet: str | None = None,
        excluded_allergens: list[str] | None = None,
        limit: int = 6,
    ) -> MenuRecommendationsResponse:
        """Return safe complementary dishes from the same restaurant."""
        restaurant = await self._restaurants.get_by_id(restaurant_id)
        if restaurant is None:
            raise NotFoundError("Restaurant not found")

        all_items = await self._menus.list_by_restaurant(
            restaurant_id,
            available_only=True,
            limit=500,
        )
        blocked_allergens = excluded_allergens or []
        exclude_set = set(dish_ids or [])

        # Determine source categories from selected dish IDs and explicit hints.
        source_cats: list[str] = []
        for item in all_items:
            if item.id in exclude_set and item.category:
                cat_key = item.category.strip().lower()
                if cat_key not in source_cats:
                    source_cats.append(cat_key)
        for cat in categories or []:
            cat_key = cat.strip().lower()
            if cat_key and cat_key not in source_cats:
                source_cats.append(cat_key)

        target_plan: list[tuple[str, str]] = []
        seen_targets: set[str] = set()
        for src_cat in source_cats:
            for tgt_cat, reason in CATEGORY_PAIRINGS.get(src_cat, DEFAULT_PAIRINGS):
                if tgt_cat not in seen_targets and tgt_cat not in source_cats:
                    seen_targets.add(tgt_cat)
                    target_plan.append((tgt_cat, reason))
        for tgt_cat, reason in DEFAULT_PAIRINGS:
            if tgt_cat not in seen_targets and tgt_cat not in source_cats:
                seen_targets.add(tgt_cat)
                target_plan.append((tgt_cat, reason))

        safe_candidates = [
            item
            for item in all_items
            if item.id not in exclude_set
            and is_dish_safe_for_diet(item, diet)
            and is_dish_safe_for_allergens(item, blocked_allergens)
        ]

        # Sort candidates by rating desc, then price asc for best value picks.
        safe_candidates.sort(key=lambda d: (-(d.rating or 0.0), d.price_paise))

        picked: list[DishRecommendation] = []
        picked_ids: set[UUID] = set()

        # Round-robin across target pairing categories for diverse suggestions.
        max_per_target = 3
        for tgt_cat, reason in target_plan:
            if len(picked) >= limit:
                break
            added = 0
            for item in safe_candidates:
                if item.id in picked_ids:
                    continue
                if (item.category or "").strip().lower() == tgt_cat:
                    picked.append(self._to_rec(item, reason))
                    picked_ids.add(item.id)
                    added += 1
                    if added >= max_per_target or len(picked) >= limit:
                        break

        # Top up with any remaining safe dish if fewer than `limit`.
        if len(picked) < limit:
            for item in safe_candidates:
                if item.id in picked_ids:
                    continue
                picked.append(self._to_rec(item, "Popular at this kitchen"))
                picked_ids.add(item.id)
                if len(picked) >= limit:
                    break

        return MenuRecommendationsResponse(
            restaurant_id=restaurant.id,
            items=picked,
            total_items=len(picked),
        )

    @staticmethod
    def _to_rec(item: MenuItem, reason: str) -> DishRecommendation:
        return DishRecommendation(
            id=item.id,
            external_id=item.external_id,
            restaurant_id=item.restaurant_id,
            name=item.name,
            category=item.category,
            price_paise=item.price_paise,
            diet_type=item.diet_type,
            is_jain_friendly=item.is_jain_friendly,
            rating=item.rating,
            image_url=item.image_url,
            reason=reason,
        )
