"""Restaurant menu API routes."""

from uuid import UUID

from fastapi import APIRouter, Query

from twiggy.dependencies import DbSessionDep
from twiggy.modules.catalog.menu_service import MenuService
from twiggy.modules.catalog.recommendation_service import RecommendationService
from twiggy.schemas.menu import MenuRecommendationsResponse, RestaurantMenuResponse

router = APIRouter(prefix="/restaurants", tags=["menus"])


@router.get("/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
async def get_restaurant_menu(
    restaurant_id: UUID,
    session: DbSessionDep,
    diet: str | None = Query(default=None, max_length=20),
    exclude_allergens: str | None = Query(default=None, max_length=300),
    max_price_paise: int | None = Query(default=None, ge=0),
    available_only: bool = Query(default=True),
) -> RestaurantMenuResponse:
    """Return menu items for a restaurant with deterministic safety filtering."""
    allergens = (
        [part.strip() for part in exclude_allergens.split(",") if part.strip()]
        if exclude_allergens
        else []
    )
    service = MenuService(session)
    return await service.get_menu(
        restaurant_id,
        diet=diet,
        excluded_allergens=allergens,
        max_price_paise=max_price_paise,
        available_only=available_only,
    )


@router.get(
    "/{restaurant_id}/menu/recommendations",
    response_model=MenuRecommendationsResponse,
)
async def get_menu_recommendations(
    restaurant_id: UUID,
    session: DbSessionDep,
    dish_ids: str | None = Query(default=None, max_length=800),
    categories: str | None = Query(default=None, max_length=300),
    diet: str | None = Query(default=None, max_length=20),
    exclude_allergens: str | None = Query(default=None, max_length=300),
    limit: int = Query(default=6, ge=1, le=12),
) -> MenuRecommendationsResponse:
    """Return safe complementary dishes from the same restaurant."""
    parsed_ids: list[UUID] = []
    if dish_ids:
        for raw in dish_ids.split(","):
            token = raw.strip()
            if not token:
                continue
            try:
                parsed_ids.append(UUID(token))
            except ValueError:
                continue
    parsed_cats = (
        [part.strip() for part in categories.split(",") if part.strip()] if categories else []
    )
    allergens = (
        [part.strip() for part in exclude_allergens.split(",") if part.strip()]
        if exclude_allergens
        else []
    )
    service = RecommendationService(session)
    return await service.recommend_for_restaurant(
        restaurant_id,
        dish_ids=parsed_ids,
        categories=parsed_cats,
        diet=diet,
        excluded_allergens=allergens,
        limit=limit,
    )
