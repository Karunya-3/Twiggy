"""Deterministic Delivery ETA calculation using Haversine distance."""

from __future__ import annotations

import math
from app.core.config import get_settings
from app.schemas.restaurant import ETAResponse

EARTH_RADIUS_KM = 6371.0

CITY_CENTER_COORDINATES: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def resolve_city_coordinates(city: str | None) -> tuple[float | None, float | None]:
    """Return default city-center (lat, lng) for known cities, else (None, None)."""
    if not city:
        return None, None
    return CITY_CENTER_COORDINATES.get(city.strip().lower(), (None, None))


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def calculate_delivery_eta(
    *,
    prep_minutes: int,
    restaurant_lat: float | None,
    restaurant_lng: float | None,
    user_lat: float | None,
    user_lng: float | None,
) -> ETAResponse:
    """Calculate ETA = Preparation Time + Travel Time.

    Uses configurable average speed and static traffic buffer when coordinates
    are present, or a documented fallback travel estimate when coordinates are missing.
    Does not claim real-time traffic prediction.
    """
    settings = get_settings()
    if (
        restaurant_lat is not None
        and restaurant_lng is not None
        and user_lat is not None
        and user_lng is not None
    ):
        dist = round(haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng), 2)
        speed = max(settings.DELIVERY_SPEED_KMPH, 1.0)
        travel = max(1, round((dist / speed) * 60.0) + settings.DELIVERY_TRAFFIC_BUFFER_MIN)
        return ETAResponse(
            prep_minutes=prep_minutes,
            travel_minutes=travel,
            eta_minutes=prep_minutes + travel,
            distance_km=dist,
            is_fallback_estimate=False,
            note=(
                f"Estimated from Haversine distance ({dist} km) at configured "
                f"{speed} km/h plus {settings.DELIVERY_TRAFFIC_BUFFER_MIN} min buffer."
            ),
        )

    fallback = settings.DELIVERY_FALLBACK_TRAVEL_MIN
    return ETAResponse(
        prep_minutes=prep_minutes,
        travel_minutes=fallback,
        eta_minutes=prep_minutes + fallback,
        distance_km=None,
        is_fallback_estimate=True,
        note=(
            f"Fallback travel estimate ({fallback} min) used because customer or "
            "restaurant coordinates are unavailable."
        ),
    )
