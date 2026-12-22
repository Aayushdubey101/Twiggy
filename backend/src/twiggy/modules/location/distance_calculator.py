"""Deterministic zero-latency coordinates and Haversine distance calculator."""

import hashlib
import math

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "prayagraj": (25.4358, 81.8463),
    "lucknow": (26.8467, 80.9462),
    "kanpur": (26.4499, 80.3319),
    "varanasi": (25.3176, 82.9739),
    "noida": (28.5355, 77.3910),
    "delhi": (28.6139, 77.2090),
    "gurugram": (28.4595, 77.0266),
    "jaipur": (26.9124, 75.7873),
    "udaipur": (24.5854, 73.7125),
    "agra": (27.1767, 78.0081),
    "mumbai": (19.0760, 72.8777),
    "pune": (18.5204, 73.8567),
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "ahmedabad": (23.0225, 72.5714),
    "surat": (21.1702, 72.8311),
    "nagpur": (21.1458, 79.0882),
    "chandigarh": (30.7333, 76.7794),
    "indore": (22.7196, 75.8577),
    "bhopal": (23.2599, 77.4126),
    "patna": (25.5941, 85.1376),
    "kochi": (9.9312, 76.2673),
    "guwahati": (26.1445, 91.7362),
    "mysuru": (12.2958, 76.6394),
    "thiruvananthapuram": (8.5241, 76.9366),
    "visakhapatnam": (17.6868, 83.2185),
}

# Real-world coordinates for common Indian city localities (matched by substring).
KNOWN_LOCALITIES: dict[str, dict[str, tuple[float, float]]] = {
    "prayagraj": {
        "naini": (25.3894, 81.8698),
        "georgetown": (25.4480, 81.8594),
        "george town": (25.4480, 81.8594),
        "civil lines": (25.4539, 81.8336),
        "ashok nagar": (25.4622, 81.8168),
        "katra": (25.4659, 81.8548),
        "allahpur": (25.4489, 81.8742),
        "tagore town": (25.4465, 81.8660),
        "jhusi": (25.4240, 81.9082),
        "daraganj": (25.4368, 81.8842),
        "sangam": (25.4282, 81.8866),
        "teliyarganj": (25.4922, 81.8632),
        "lukarganj": (25.4384, 81.8117),
        "kareli": (25.4227, 81.8147),
        "rajrooppur": (25.4382, 81.7973),
        "jhalwa": (25.4301, 81.7712),
        "sulem sarai": (25.4451, 81.7876),
        "chowk": (25.4375, 81.8330),
        "mutthiganj": (25.4287, 81.8435),
        "bairahana": (25.4360, 81.8535),
        "rambagh": (25.4426, 81.8459),
        "teliarganj": (25.4922, 81.8632),
    },
    "lucknow": {
        "gomti nagar": (26.8544, 81.0007),
        "hazratganj": (26.8467, 80.9462),
        "aliganj": (26.8891, 80.9395),
        "indira nagar": (26.8821, 80.9949),
        "aminabad": (26.8473, 80.9255),
        "charbagh": (26.8318, 80.9191),
        "rajajipuram": (26.8442, 80.8768),
    },
    "kanpur": {
        "swaroop nagar": (26.4810, 80.3121),
        "civil lines": (26.4730, 80.3490),
        "kakadeo": (26.4765, 80.2891),
        "kidwai nagar": (26.4289, 80.3316),
    },
    "varanasi": {
        "lanka": (25.2797, 83.0014),
        "sigra": (25.3183, 82.9877),
        "godowlia": (25.3106, 83.0067),
        "assighat": (25.2890, 83.0066),
        "bhelupur": (25.2974, 82.9964),
    },
    "delhi": {
        "connaught place": (28.6315, 77.2167),
        "hauz khas": (28.5494, 77.2001),
        "karol bagh": (28.6519, 77.1909),
        "saket": (28.5245, 77.2066),
        "dwarka": (28.5921, 77.0460),
    },
    "noida": {
        "sector 18": (28.5708, 77.3261),
        "sector 62": (28.6279, 77.3649),
        "sector 137": (28.5048, 77.4106),
    },
}


def resolve_point(city: str | None, area_or_address: str | None = None) -> tuple[float, float]:
    """Return real locality coordinates when known, else deterministic city-area point."""
    city_key = (city or "Prayagraj").strip().lower()
    base_lat, base_lng = CITY_CENTERS.get(city_key, CITY_CENTERS["prayagraj"])
    hint = (area_or_address or "").strip().lower()
    if not hint:
        return base_lat, base_lng

    city_localities = KNOWN_LOCALITIES.get(city_key, {})
    for name, coords in city_localities.items():
        if name in hint:
            # Tiny deterministic jitter (~100-200m) so multiple kitchens in same area don't stack.
            digest = hashlib.sha256(f"{city_key}:{hint}".encode()).digest()
            lat_j = ((digest[0] / 255.0) - 0.5) * 0.003
            lng_j = ((digest[1] / 255.0) - 0.5) * 0.003
            return round(coords[0] + lat_j, 5), round(coords[1] + lng_j, 5)

    digest = hashlib.sha256(f"{city_key}:{hint}".encode()).digest()
    # Spread unknown areas cleanly within ~3.5 km radius inside the city.
    lat_offset = ((digest[0] / 255.0) - 0.5) * 0.055
    lng_offset = ((digest[1] / 255.0) - 0.5) * 0.055
    return round(base_lat + lat_offset, 5), round(base_lng + lng_offset, 5)


_DIRECTIONS_DEG: tuple[float, ...] = (0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0)


def resolve_kitchen_point(
    customer_lat: float,
    customer_lng: float,
    estimated_delivery_minutes: int,
    seed: str,
) -> tuple[float, float]:
    """Place kitchen at an ETA-proportional distance in a seeded compass direction (N/NE/E/...)."""
    safe_eta = max(5, estimated_delivery_minutes)
    # Realistic city scooter distance (~1.8 km for 10m, ~5.0 km for 30m, ~8.0 km for 50m).
    distance_km = min(9.5, max(1.2, safe_eta * 0.16))

    digest = hashlib.sha256(seed.encode()).digest()
    base_bearing = _DIRECTIONS_DEG[digest[0] % len(_DIRECTIONS_DEG)]
    jitter = ((digest[1] / 255.0) - 0.5) * 20.0
    bearing_rad = math.radians(base_bearing + jitter)

    radius_km = 6371.0
    angular_dist = distance_km / radius_km
    lat1 = math.radians(customer_lat)
    lng1 = math.radians(customer_lng)

    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular_dist)
        + math.cos(lat1) * math.sin(angular_dist) * math.cos(bearing_rad)
    )
    lng2 = lng1 + math.atan2(
        math.sin(bearing_rad) * math.sin(angular_dist) * math.cos(lat1),
        math.cos(angular_dist) - math.sin(lat1) * math.sin(lat2),
    )
    return round(math.degrees(lat2), 5), round(math.degrees(lng2), 5)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(radius_km * c, 2)
