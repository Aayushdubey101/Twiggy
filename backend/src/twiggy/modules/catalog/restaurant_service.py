"""Domain service for restaurant discovery and authoritative lookup."""

from math import atan2, cos, radians, sin, sqrt
from typing import Any
from uuid import UUID

from sqlalchemy import exists, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.enums import DietType
from twiggy.core.exceptions import NotFoundError
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.models.restaurant import Restaurant
from twiggy.modules.search.eta_calculator import estimate_delivery_minutes
from twiggy.modules.search.query_parser import parse_search_query
from twiggy.modules.search.spell_corrector import normalize_search_query
from twiggy.modules.search.typesense_client import search_restaurant_hybrid_external_ids
from twiggy.schemas.menu import DishSearchHit
from twiggy.schemas.restaurant import RestaurantSearchQuery, RestaurantSummary


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    d_lat = radians(lat2 - lat1)
    d_lng = radians(lng2 - lng1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    return round(2 * r * atan2(sqrt(a), sqrt(1 - a)), 2)


class RestaurantService:
    """Provides deterministic restaurant search and detail lookups from PostgreSQL."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def search(self, params: RestaurantSearchQuery) -> tuple[list[RestaurantSummary], int]:
        """Search restaurants with hard filters enforced without silent relaxation."""
        parsed = parse_search_query(params.query)
        effective_diet = params.diet or (parsed.diet.value if parsed.diet else None)
        effective_max_price = (
            params.max_price_for_two_paise
            if params.max_price_for_two_paise is not None
            else parsed.max_budget_paise
        )
        effective_min_rating = (
            params.min_rating if params.min_rating is not None else parsed.min_rating
        )

        stmt = select(Restaurant)
        count_stmt = select(func.count()).select_from(Restaurant)

        conditions: list[Any] = [Restaurant.status == "active"]
        if params.city:
            conditions.append(func.lower(Restaurant.city) == params.city.strip().lower())
        if params.open_only:
            conditions.append(Restaurant.is_open.is_(True))
        if effective_diet == DietType.VEG.value:
            conditions.append(Restaurant.is_veg_only.is_(True))
        elif effective_diet == DietType.JAIN.value:
            conditions.append(
                exists(
                    select(MenuItem.id).where(
                        MenuItem.restaurant_id == Restaurant.id,
                        MenuItem.is_available.is_(True),
                        MenuItem.diet_type == DietType.JAIN.value,
                    )
                )
            )
        elif effective_diet == DietType.EGGETARIAN.value:
            conditions.append(
                exists(
                    select(MenuItem.id).where(
                        MenuItem.restaurant_id == Restaurant.id,
                        MenuItem.is_available.is_(True),
                        MenuItem.diet_type.in_(["eggetarian", "egg"]),
                    )
                )
            )
        elif effective_diet == DietType.NONVEG.value:
            conditions.append(
                exists(
                    select(MenuItem.id).where(
                        MenuItem.restaurant_id == Restaurant.id,
                        MenuItem.is_available.is_(True),
                        MenuItem.diet_type == DietType.NONVEG.value,
                    )
                )
            )
        if effective_max_price is not None:
            conditions.append(
                (Restaurant.price_for_two_paise > 0)
                & (Restaurant.price_for_two_paise <= effective_max_price)
            )
        if effective_min_rating is not None:
            conditions.append(Restaurant.rating >= effective_min_rating)
        if params.query.strip():
            normalized_q = normalize_search_query(params.query)
            pattern = f"%{normalized_q}%"
            dish_conditions = [
                MenuItem.restaurant_id == Restaurant.id,
                MenuItem.is_available.is_(True),
                MenuItem.name.ilike(pattern) | MenuItem.category.ilike(pattern),
            ]
            if effective_diet == DietType.VEG.value:
                dish_conditions.append(
                    MenuItem.diet_type.in_([DietType.VEG.value, DietType.JAIN.value])
                )
            elif effective_diet == DietType.JAIN.value:
                dish_conditions.append(MenuItem.diet_type == DietType.JAIN.value)
            elif effective_diet == DietType.EGGETARIAN.value:
                dish_conditions.append(MenuItem.diet_type.in_(["eggetarian", "egg"]))
            elif effective_diet == DietType.NONVEG.value:
                dish_conditions.append(MenuItem.diet_type == DietType.NONVEG.value)
            dish_exists = exists(select(MenuItem.id).where(*dish_conditions))
            conditions.append(
                Restaurant.name.ilike(pattern) | Restaurant.area.ilike(pattern) | dish_exists
            )

        if params.cuisine:
            wanted = params.cuisine.strip().lower()
            conditions.append(
                text(
                    "EXISTS (SELECT 1 FROM jsonb_array_elements_text(restaurants.cuisines) "
                    "AS _c WHERE lower(_c) = :wanted_cuisine)"
                ).bindparams(wanted_cuisine=wanted)
            )

        has_geo = params.lat is not None and params.lng is not None
        dist_expr: Any | None = None
        if has_geo:
            assert params.lat is not None and params.lng is not None
            lat_r = radians(params.lat)
            cos_lat = cos(lat_r)
            dist_expr = (
                6371.0
                * 2.0
                * func.asin(
                    func.sqrt(
                        func.least(
                            1.0,
                            func.power(
                                func.sin(func.radians(Restaurant.latitude - params.lat) / 2), 2
                            )
                            + cos_lat
                            * func.cos(func.radians(Restaurant.latitude))
                            * func.power(
                                func.sin(func.radians(Restaurant.longitude - params.lng) / 2), 2
                            ),
                        )
                    )
                )
            )
            if params.max_distance_km is not None:
                conditions.append(Restaurant.latitude.is_not(None))
                conditions.append(Restaurant.longitude.is_not(None))
                conditions.append(dist_expr <= params.max_distance_km)

        if conditions:
            stmt = stmt.where(*conditions)
            count_stmt = count_stmt.where(*conditions)

        if params.sort_by == "distance" and dist_expr is not None:
            ordered_stmt = stmt.order_by(
                dist_expr.asc().nullslast(), Restaurant.rating.desc(), Restaurant.name.asc()
            )
        elif params.sort_by == "popular":
            ordered_stmt = stmt.order_by(
                Restaurant.is_famous.desc(),
                Restaurant.view_count.desc(),
                Restaurant.review_count.desc(),
                Restaurant.rating.desc(),
                Restaurant.name.asc(),
            )
        elif params.sort_by == "price_asc":
            ordered_stmt = stmt.order_by(
                text("CASE WHEN restaurants.price_for_two_paise > 0 THEN 0 ELSE 1 END"),
                Restaurant.price_for_two_paise.asc(),
                Restaurant.rating.desc(),
            )
        else:
            ordered_stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.name.asc())

        total_result = await self._session.execute(count_stmt)
        total = int(total_result.scalar_one())
        paginated_stmt = ordered_stmt.limit(params.limit).offset(params.offset)
        rows = list((await self._session.execute(paginated_stmt)).scalars().all())

        # When literal SQL search finds nothing for a natural-language mood query,
        # fall back to Typesense hybrid vector search while preserving all hard filters.
        if total == 0 and params.query.strip():
            hybrid_ids = search_restaurant_hybrid_external_ids(
                query=params.query,
                city=params.city,
                diet=effective_diet,
                open_only=params.open_only,
                max_price_for_two_paise=effective_max_price,
                min_rating=effective_min_rating,
                limit=params.limit + params.offset,
            )
            if hybrid_ids:
                id_rank = {ext_id: idx for idx, ext_id in enumerate(hybrid_ids)}
                h_stmt = select(Restaurant).where(Restaurant.external_id.in_(hybrid_ids))
                h_rows = list((await self._session.execute(h_stmt)).scalars().all())
                if params.cuisine:
                    wanted = params.cuisine.strip().lower()
                    h_rows = [
                        r for r in h_rows if any(c.lower() == wanted for c in (r.cuisines or []))
                    ]
                h_rows.sort(key=lambda r: id_rank.get(r.external_id, len(id_rank)))
                total = len(h_rows)
                rows = h_rows[params.offset : params.offset + params.limit]

        summaries = [
            self._to_summary(row, user_lat=params.lat, user_lng=params.lng) for row in rows
        ]
        return summaries, total

    async def search_dishes(
        self,
        *,
        query: str,
        city: str | None = None,
        diet: str | None = None,
        open_only: bool = True,
        limit: int = 8,
    ) -> list[DishSearchHit]:
        """Search available dishes by name with parent restaurant metadata."""
        cleaned = normalize_search_query(query)
        if not cleaned:
            return []

        pattern = f"%{cleaned}%"
        stmt = (
            select(MenuItem, Restaurant)
            .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
            .where(
                Restaurant.status == "active",
                MenuItem.is_available.is_(True),
                MenuItem.name.ilike(pattern) | MenuItem.category.ilike(pattern),
            )
        )
        if city:
            stmt = stmt.where(func.lower(Restaurant.city) == city.strip().lower())
        if open_only:
            stmt = stmt.where(Restaurant.is_open.is_(True))
        if diet == DietType.VEG.value:
            stmt = stmt.where(MenuItem.diet_type.in_([DietType.VEG.value, DietType.JAIN.value]))
        elif diet == DietType.JAIN.value:
            stmt = stmt.where(MenuItem.diet_type == DietType.JAIN.value)
        elif diet == DietType.EGGETARIAN.value:
            stmt = stmt.where(MenuItem.diet_type.in_(["eggetarian", "egg"]))
        elif diet == DietType.NONVEG.value:
            stmt = stmt.where(MenuItem.diet_type == DietType.NONVEG.value)

        stmt = stmt.order_by(Restaurant.rating.desc(), MenuItem.price_paise.asc()).limit(limit)
        rows = (await self._session.execute(stmt)).all()
        return [
            DishSearchHit(
                menu_item_id=dish.id,
                dish_name=dish.name,
                category=dish.category,
                price_paise=dish.price_paise,
                diet_type=dish.diet_type,
                is_jain_friendly=dish.is_jain_friendly,
                restaurant_id=rest.id,
                restaurant_name=rest.name,
                restaurant_area=rest.area,
                restaurant_city=rest.city,
                restaurant_rating=rest.rating,
                restaurant_is_open=rest.is_open,
                dish_image_url=dish.image_url,
                spice_level_int=dish.spice_level_int,
                dish_rating=dish.rating,
            )
            for dish, rest in rows
        ]

    async def get_by_id(self, restaurant_id: UUID) -> RestaurantSummary:
        """Fetch a single restaurant by UUID or raise NotFoundError."""
        result = await self._session.execute(
            select(Restaurant).where(Restaurant.id == restaurant_id)
        )
        restaurant = result.scalar_one_or_none()
        if restaurant is None:
            raise NotFoundError("Restaurant not found")
        return self._to_summary(restaurant)

    def _to_summary(
        self,
        restaurant: Restaurant,
        *,
        user_lat: float | None = None,
        user_lng: float | None = None,
    ) -> RestaurantSummary:
        eta = estimate_delivery_minutes(prep_time_minutes=restaurant.avg_prep_time_minutes)
        distance_km: float | None = None
        if (
            user_lat is not None
            and user_lng is not None
            and restaurant.latitude is not None
            and restaurant.longitude is not None
        ):
            distance_km = _haversine_km(
                user_lat, user_lng, restaurant.latitude, restaurant.longitude
            )
        return RestaurantSummary(
            id=restaurant.id,
            external_id=restaurant.external_id,
            name=restaurant.name,
            description=restaurant.description,
            cuisines=list(restaurant.cuisines or []),
            city=restaurant.city,
            area=restaurant.area,
            latitude=restaurant.latitude,
            longitude=restaurant.longitude,
            rating=restaurant.rating,
            avg_prep_time_minutes=restaurant.avg_prep_time_minutes,
            estimated_delivery_minutes=eta,
            distance_km=distance_km,
            price_for_two_paise=restaurant.price_for_two_paise,
            price_band=restaurant.price_band,
            is_open=restaurant.is_open,
            is_veg_only=restaurant.is_veg_only,
            is_jain_friendly=restaurant.is_jain_friendly,
            opens_at=restaurant.opens_at,
            closes_at=restaurant.closes_at,
            image_url=restaurant.image_url,
            image_source=restaurant.image_source,
            image_attribution=restaurant.image_attribution,
            data_source=restaurant.data_source,
            verification_status=restaurant.verification_status,
        )
