"""Pydantic schemas for restaurant menu items."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MenuItemResponse(BaseModel):
    """Public representation of a menu dish."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_id: str
    restaurant_id: UUID
    name: str
    description: str | None = None
    category: str | None = None
    price_paise: int = Field(ge=0)
    prep_time_minutes: int = Field(ge=0)
    diet_type: str
    is_jain_friendly: bool
    spice_level: str | None = None
    spice_level_int: int | None = Field(default=None, ge=0, le=5)
    rating: float | None = Field(default=None, ge=0, le=5)
    # None means allergen data is missing and must not be treated as allergen-free.
    allergens: list[str] | None = None
    is_available: bool
    image_url: str | None = None
    image_source: str | None = None
    image_attribution: str | None = None
    data_source: str = "dev_seed"
    verification_status: str = "estimated"


class RestaurantMenuResponse(BaseModel):
    """Menu payload grouping a restaurant summary with its dishes."""

    restaurant_id: UUID
    restaurant_name: str
    is_open: bool
    items: list[MenuItemResponse]
    total_items: int = Field(ge=0)


class DishSearchHit(BaseModel):
    """Compact dish search result with parent restaurant info."""

    menu_item_id: UUID
    dish_name: str
    category: str | None = None
    price_paise: int = Field(ge=0)
    diet_type: str
    is_jain_friendly: bool
    restaurant_id: UUID
    restaurant_name: str
    restaurant_area: str | None = None
    restaurant_city: str
    restaurant_rating: float = Field(ge=0, le=5)
    restaurant_is_open: bool
    dish_image_url: str | None = None
    spice_level_int: int | None = Field(default=None, ge=0, le=5)
    dish_rating: float | None = Field(default=None, ge=0, le=5)


class DishRecommendation(BaseModel):
    """Same-restaurant pairing recommendation shown on menu and cart screens."""

    id: UUID
    external_id: str
    restaurant_id: UUID
    name: str
    category: str | None = None
    price_paise: int = Field(ge=0)
    diet_type: str
    is_jain_friendly: bool
    rating: float | None = Field(default=None, ge=0, le=5)
    image_url: str | None = None
    reason: str


class MenuRecommendationsResponse(BaseModel):
    """Pairing recommendations response for a single restaurant."""

    restaurant_id: UUID
    items: list[DishRecommendation]
    total_items: int = Field(ge=0)
