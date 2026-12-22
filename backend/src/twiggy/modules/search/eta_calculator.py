"""ETA calculation combining dish prep time and estimated travel time."""

from math import atan2, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0
DEFAULT_TRAVEL_SPEED_KMPH = 22.0
DEFAULT_TRAVEL_MINUTES = 12


def haversine_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    d_lat = radians(lat2 - lat1)
    d_lon = radians(lon2 - lon1)
    a = (
        sin(d_lat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    )
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return EARTH_RADIUS_KM * c


def estimate_delivery_minutes(
    *,
    prep_time_minutes: int,
    restaurant_lat: float | None = None,
    restaurant_lon: float | None = None,
    user_lat: float | None = None,
    user_lon: float | None = None,
) -> int:
    """Estimate total delivery ETA in minutes from prep time plus travel time."""
    if (
        restaurant_lat is None
        or restaurant_lon is None
        or user_lat is None
        or user_lon is None
    ):
        travel_minutes = DEFAULT_TRAVEL_MINUTES
    else:
        distance_km = haversine_distance_km(restaurant_lat, restaurant_lon, user_lat, user_lon)
        travel_minutes = max(5, round((distance_km / DEFAULT_TRAVEL_SPEED_KMPH) * 60))
    return max(0, prep_time_minutes) + travel_minutes
