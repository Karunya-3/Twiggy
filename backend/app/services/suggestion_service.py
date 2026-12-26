"""Context-aware dish suggestions based on time of day and free Open-Meteo weather."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from app.repositories.restaurant_repo import RestaurantRepository
from app.services.eta_service import resolve_city_coordinates
from app.services.safety_service import validate_dish_for_user


def _time_of_day_context(now_utc: datetime | None = None) -> tuple[str, str, list[str]]:
    """Return (time_bucket, reason, preferred_cuisines) for IST (+05:30)."""
    dt = now_utc or datetime.now(timezone.utc)
    ist_hour = (dt.hour + 5 + (dt.minute + 30) // 60) % 24
    if 6 <= ist_hour < 11:
        return "breakfast", "Morning breakfast favourites", ["South Indian", "Healthy"]
    if 11 <= ist_hour < 16:
        return "lunch", "Hearty midday lunch picks", ["North Indian", "Biryani", "South Indian"]
    if 16 <= ist_hour < 19:
        return "snack", "Evening tea-time snacks & chaat", ["Street Food", "Desserts"]
    if 19 <= ist_hour < 23:
        return "dinner", "Popular dinner choices", ["North Indian", "Biryani", "Chinese"]
    return "late_night", "Late-night comfort food", ["Biryani", "Street Food", "Desserts"]


async def fetch_weather_context(lat: float | None, lng: float | None) -> dict[str, Any]:
    """Fetch free Open-Meteo weather without requiring any API key."""
    if lat is None or lng is None:
        return {"available": False, "condition": "unknown", "temperature_c": None}

    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude": lat, "longitude": lng, "current_weather": "true"},
            )
            if resp.status_code != 200:
                return {"available": False, "condition": "unknown", "temperature_c": None}
            cw = resp.json().get("current_weather") or {}
            temp = cw.get("temperature")
            code = int(cw.get("weathercode", 0))
            if code in {51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99}:
                cond = "rainy"
            elif temp is not None and float(temp) >= 32.0:
                cond = "hot"
            elif temp is not None and float(temp) <= 18.0:
                cond = "cool"
            else:
                cond = "pleasant"
            return {"available": True, "condition": cond, "temperature_c": temp}
    except Exception:
        return {"available": False, "condition": "unknown", "temperature_c": None}


class SuggestionService:
    def __init__(self, repo: RestaurantRepository) -> None:
        self.repo = repo

    async def get_contextual_suggestions(
        self, user: dict[str, Any], *, limit: int = 6
    ) -> dict[str, Any]:
        city = str(user.get("city", "Bengaluru"))
        lat, lng = user.get("lat"), user.get("lng")
        if lat is None or lng is None:
            lat, lng = resolve_city_coordinates(city)

        time_bucket, time_reason, preferred_cuisines = _time_of_day_context()
        weather = await fetch_weather_context(lat, lng)

        weather_note = ""
        if weather["condition"] == "rainy":
            preferred_cuisines = ["Street Food", "Chinese", "Biryani"]
            weather_note = f"Rainy weather ({weather['temperature_c']}°C) — warm & comforting picks."
        elif weather["condition"] == "hot":
            preferred_cuisines = ["Healthy", "Desserts", "South Indian"]
            weather_note = f"Warm weather ({weather['temperature_c']}°C) — lighter & cooling picks."
        elif weather["condition"] == "cool":
            preferred_cuisines = ["North Indian", "Biryani", "Chinese"]
            weather_note = f"Cool weather ({weather['temperature_c']}°C) — hot & hearty picks."

        restaurants, _ = await self.repo.search_restaurants(
            city=city, is_open=True, limit=25, offset=0
        )
        # Prioritize matching cuisines first
        restaurants.sort(
            key=lambda r: (
                0 if r.get("cuisine") in preferred_cuisines else 1,
                -float(r.get("rating", 0)),
            )
        )

        suggestions: list[dict[str, Any]] = []
        for rest in restaurants[:8]:
            dishes, _ = await self.repo.get_menu(rest["id"], available_only=True, limit=15)
            for d in dishes:
                safety = validate_dish_for_user(user=user, restaurant=rest, dish=d)
                if not safety.allowed:
                    continue
                suggestions.append(
                    {
                        "dish_id": d["id"],
                        "dish_name": d["name"],
                        "restaurant_id": rest["id"],
                        "restaurant_name": rest["name"],
                        "cuisine": rest["cuisine"],
                        "price": float(d["price"]),
                        "veg_type": d["veg_type"],
                        "spice_level": int(d["spice_level"]),
                        "prep_minutes": int(d["prep_minutes"]),
                    }
                )
                break
            if len(suggestions) >= limit:
                break

        return {
            "city": city,
            "time_of_day": time_bucket,
            "weather": weather,
            "headline": weather_note or time_reason,
            "suggestions": suggestions,
        }
