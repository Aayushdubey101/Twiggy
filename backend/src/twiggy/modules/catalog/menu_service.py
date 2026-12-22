"""Domain service for retrieving and strictly filtering restaurant menus."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.enums import DietType
from twiggy.core.exceptions import NotFoundError
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.repositories.menu_repository import MenuRepository
from twiggy.database.repositories.restaurant_repository import RestaurantRepository
from twiggy.schemas.menu import MenuItemResponse, RestaurantMenuResponse


def is_dish_safe_for_diet(item: MenuItem, diet: str | None) -> bool:
    """Apply deterministic dietary compatibility rules."""
    if not diet or diet == DietType.NONVEG.value:
        return True
    if diet == DietType.JAIN.value:
        return item.is_jain_friendly is True and item.diet_type in {
            DietType.VEG.value,
            DietType.JAIN.value,
        }
    if diet == DietType.VEG.value:
        return item.diet_type in {DietType.VEG.value, DietType.JAIN.value}
    if diet == DietType.EGGETARIAN.value:
        return item.diet_type in {
            DietType.VEG.value,
            DietType.JAIN.value,
            DietType.EGGETARIAN.value,
        }
    return False


def is_dish_safe_for_allergens(item: MenuItem, excluded_allergens: list[str]) -> bool:
    """Block dishes containing declared allergens or missing allergen metadata."""
    if not excluded_allergens:
        return True
    if item.allergens is None:
        return False
    dish_allergens = {a.strip().lower() for a in item.allergens}
    blocked = {a.strip().lower() for a in excluded_allergens if a.strip()}
    return dish_allergens.isdisjoint(blocked)


class MenuService:
    """Fetches restaurant menus from PostgreSQL with strict diet/allergen filtering."""

    def __init__(self, session: AsyncSession) -> None:
        self._restaurants = RestaurantRepository(session)
        self._menus = MenuRepository(session)

    async def get_menu(
        self,
        restaurant_id: UUID,
        *,
        diet: str | None = None,
        excluded_allergens: list[str] | None = None,
        max_price_paise: int | None = None,
        available_only: bool = True,
    ) -> RestaurantMenuResponse:
        """Return filtered menu items for a restaurant."""
        restaurant = await self._restaurants.get_by_id(restaurant_id)
        if restaurant is None:
            raise NotFoundError("Restaurant not found")

        items = await self._menus.list_by_restaurant(
            restaurant_id,
            available_only=available_only,
            limit=500,
        )
        blocked_allergens = excluded_allergens or []

        filtered = [
            item
            for item in items
            if is_dish_safe_for_diet(item, diet)
            and is_dish_safe_for_allergens(item, blocked_allergens)
            and (max_price_paise is None or item.price_paise <= max_price_paise)
        ]

        return RestaurantMenuResponse(
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            is_open=restaurant.is_open,
            items=[MenuItemResponse.model_validate(item) for item in filtered],
            total_items=len(filtered),
        )
