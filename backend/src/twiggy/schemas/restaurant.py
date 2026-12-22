"""Pydantic schemas for restaurant discovery and details."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RestaurantSummary(BaseModel):
    """Compact restaurant representation returned in search and listing endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_id: str
    name: str
    description: str | None = None
    cuisines: list[str] = Field(default_factory=list)
    city: str
    area: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    rating: float = Field(ge=0, le=5)
    view_count: int = Field(default=0, ge=0)
    review_count: int = Field(default=0, ge=0)
    is_famous: bool = False
    avg_prep_time_minutes: int = Field(ge=0)
    estimated_delivery_minutes: int | None = Field(default=None, ge=0)
    distance_km: float | None = Field(default=None, ge=0)
    price_for_two_paise: int = Field(ge=0)
    price_band: int | None = Field(default=None, ge=1, le=4)
    is_open: bool
    is_veg_only: bool
    is_jain_friendly: bool
    opens_at: str | None = None
    closes_at: str | None = None
    image_url: str | None = None
    image_source: str | None = None
    image_attribution: str | None = None
    data_source: str = "dev_seed"
    verification_status: str = "estimated"


class RestaurantSearchQuery(BaseModel):
    """Validated query parameters for deterministic restaurant search."""

    query: str = ""
    city: str | None = None
    cuisine: str | None = None
    diet: str | None = None
    allergens_exclude: list[str] = Field(default_factory=list)
    max_price_for_two_paise: int | None = Field(default=None, ge=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    open_only: bool = True
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    max_distance_km: float | None = Field(default=None, gt=0, le=200)
    sort_by: str = Field(default="rating")
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
