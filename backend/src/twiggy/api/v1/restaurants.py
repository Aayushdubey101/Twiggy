"""Restaurant discovery API routes."""

from uuid import UUID

from fastapi import APIRouter, Query, Response

from twiggy.dependencies import DbSessionDep
from twiggy.modules.catalog.restaurant_service import RestaurantService
from twiggy.modules.search.cache import (
    DEFAULT_SEARCH_CACHE_TTL_SECONDS,
    build_cache_key,
    get_cached_json,
    set_cached_json,
)
from twiggy.schemas.common import PaginatedResponse, PaginationMeta
from twiggy.schemas.menu import DishSearchHit
from twiggy.schemas.restaurant import RestaurantSearchQuery, RestaurantSummary

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


@router.get("", response_model=PaginatedResponse[RestaurantSummary])
async def search_restaurants(
    response: Response,
    session: DbSessionDep,
    query: str = Query(default="", max_length=200),
    city: str | None = Query(default=None, max_length=100),
    cuisine: str | None = Query(default=None, max_length=80),
    diet: str | None = Query(default=None, max_length=20),
    max_price_for_two_paise: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    open_only: bool = Query(default=True),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    max_distance_km: float | None = Query(default=None, gt=0, le=200),
    sort_by: str = Query(default="rating", pattern="^(rating|distance|price_asc|popular)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[RestaurantSummary]:
    """Search restaurants using deterministic hard filters with Redis caching."""
    cache_key = build_cache_key(
        "restaurants",
        {
            "query": query.strip().lower(),
            "city": (city or "").strip().lower(),
            "cuisine": (cuisine or "").strip().lower(),
            "diet": (diet or "").strip().lower(),
            "max_price": max_price_for_two_paise,
            "min_rating": min_rating,
            "open_only": open_only,
            "lat": round(lat, 3) if lat is not None else None,
            "lng": round(lng, 3) if lng is not None else None,
            "max_dist": max_distance_km,
            "sort_by": sort_by,
            "limit": limit,
            "offset": offset,
        },
    )
    cached = await get_cached_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return PaginatedResponse[RestaurantSummary].model_validate(cached)

    service = RestaurantService(session)
    params = RestaurantSearchQuery(
        query=query,
        city=city,
        cuisine=cuisine,
        diet=diet,
        max_price_for_two_paise=max_price_for_two_paise,
        min_rating=min_rating,
        open_only=open_only,
        lat=lat,
        lng=lng,
        max_distance_km=max_distance_km,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    items, total = await service.search(params)
    payload = PaginatedResponse(
        items=items,
        pagination=PaginationMeta(total=total, limit=limit, offset=offset),
    )
    await set_cached_json(
        cache_key,
        payload.model_dump(mode="json"),
        ttl_seconds=DEFAULT_SEARCH_CACHE_TTL_SECONDS,
    )
    response.headers["X-Cache"] = "MISS"
    return payload


@router.get("/dishes/search", response_model=list[DishSearchHit])
async def search_dishes(
    response: Response,
    session: DbSessionDep,
    query: str = Query(min_length=1, max_length=200),
    city: str | None = Query(default=None, max_length=100),
    diet: str | None = Query(default=None, max_length=20),
    open_only: bool = Query(default=True),
    limit: int = Query(default=8, ge=1, le=20),
) -> list[DishSearchHit]:
    """Search available dishes by name with parent restaurant info and Redis caching."""
    cache_key = build_cache_key(
        "dishes",
        {
            "query": query.strip().lower(),
            "city": (city or "").strip().lower(),
            "diet": (diet or "").strip().lower(),
            "open_only": open_only,
            "limit": limit,
        },
    )
    cached = await get_cached_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return [DishSearchHit.model_validate(item) for item in cached]

    hits = await RestaurantService(session).search_dishes(
        query=query,
        city=city,
        diet=diet,
        open_only=open_only,
        limit=limit,
    )
    await set_cached_json(
        cache_key,
        [hit.model_dump(mode="json") for hit in hits],
        ttl_seconds=DEFAULT_SEARCH_CACHE_TTL_SECONDS,
    )
    response.headers["X-Cache"] = "MISS"
    return hits


@router.get("/{restaurant_id}", response_model=RestaurantSummary)
async def get_restaurant(
    restaurant_id: UUID,
    session: DbSessionDep,
) -> RestaurantSummary:
    """Get details for a single restaurant."""
    service = RestaurantService(session)
    return await service.get_by_id(restaurant_id)
