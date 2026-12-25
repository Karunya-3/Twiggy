"""Restaurant and menu query service with ETA and deterministic safety annotations."""

from __future__ import annotations

from typing import Any

from fastapi import status

from app.core.exceptions import AppError
from app.repositories.restaurant_repo import RestaurantRepository
from app.schemas.auth import normalize_allergen_list
from app.schemas.restaurant import (
    DishResponse,
    MenuListResponse,
    RestaurantListResponse,
    RestaurantSummary,
)
from app.services.eta_service import calculate_delivery_eta, resolve_city_coordinates
from app.services.safety_service import validate_dish_for_user

DEFAULT_RESTAURANT_PREP_MINUTES = 18


def _resolve_user_coords(user: dict[str, Any] | None) -> tuple[float | None, float | None]:
    if not user:
        return None, None
    lat, lng = user.get("lat"), user.get("lng")
    if lat is not None and lng is not None:
        return lat, lng
    return resolve_city_coordinates(user.get("city"))


def _to_restaurant_summary(
    doc: dict[str, Any],
    *,
    user: dict[str, Any] | None = None,
) -> RestaurantSummary:
    user_lat, user_lng = _resolve_user_coords(user)
    eta = calculate_delivery_eta(
        prep_minutes=DEFAULT_RESTAURANT_PREP_MINUTES,
        restaurant_lat=doc.get("lat"),
        restaurant_lng=doc.get("lng"),
        user_lat=user_lat,
        user_lng=user_lng,
    )
    return RestaurantSummary(
        id=doc["id"],
        name=doc["name"],
        city=doc["city"],
        address=doc.get("address"),
        cuisine=doc["cuisine"],
        lat=doc.get("lat"),
        lng=doc.get("lng"),
        rating=float(doc["rating"]),
        open_hours=doc["open_hours"],
        is_open=bool(doc["is_open"]),
        price_band=int(doc["price_band"]),
        description=doc["description"],
        description_untrusted=bool(doc.get("description_untrusted", True)),
        estimated_eta=eta,
    )


def _to_dish_response(
    dish: dict[str, Any],
    *,
    restaurant: dict[str, Any],
    user: dict[str, Any] | None = None,
) -> DishResponse:
    user_lat, user_lng = _resolve_user_coords(user)
    eta = calculate_delivery_eta(
        prep_minutes=int(dish["prep_minutes"]),
        restaurant_lat=restaurant.get("lat"),
        restaurant_lng=restaurant.get("lng"),
        user_lat=user_lat,
        user_lng=user_lng,
    )
    safe_for_user: bool | None = None
    safety_reasons: list[str] = []
    if user is not None:
        safety = validate_dish_for_user(user=user, restaurant=restaurant, dish=dish)
        safe_for_user = safety.allowed
        safety_reasons = safety.reasons

    allergens = list(dish.get("allergens", []))
    allergen_status = dish.get("allergen_status") or (
        "known_allergens" if allergens else "unknown"
    )
    return DishResponse(
        id=dish["id"],
        restaurant_id=dish["restaurant_id"],
        name=dish["name"],
        veg_type=dish["veg_type"],
        jain_friendly=bool(dish["jain_friendly"]),
        spice_level=int(dish["spice_level"]),
        allergens=allergens,
        allergen_status=allergen_status,
        price=float(dish["price"]),
        prep_minutes=int(dish["prep_minutes"]),
        rating=float(dish["rating"]),
        availability=dish.get("availability", True) is not False,
        safe_for_user=safe_for_user,
        safety_reasons=safety_reasons,
        estimated_eta=eta,
    )


class RestaurantService:
    def __init__(self, repo: RestaurantRepository) -> None:
        self.repo = repo

    async def search_restaurants(
        self,
        *,
        q: str | None = None,
        city: str | None = None,
        cuisine: str | None = None,
        min_rating: float | None = None,
        is_open: bool | None = None,
        max_eta_minutes: int | None = None,
        limit: int = 20,
        offset: int = 0,
        user: dict[str, Any] | None = None,
    ) -> RestaurantListResponse:
        if max_eta_minutes is None:
            docs, total = await self.repo.search_restaurants(
                q=q,
                city=city,
                cuisine=cuisine,
                min_rating=min_rating,
                is_open=is_open,
                limit=limit,
                offset=offset,
            )
            items = [_to_restaurant_summary(d, user=user) for d in docs]
            return RestaurantListResponse(items=items, total=total, limit=limit, offset=offset)

        # When filtering by estimated delivery time, fetch matching restaurants and filter deterministically
        docs, _ = await self.repo.search_restaurants(
            q=q,
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            is_open=is_open,
            limit=200,
            offset=0,
        )
        summaries = [
            s
            for s in (_to_restaurant_summary(d, user=user) for d in docs)
            if s.estimated_eta is not None and s.estimated_eta.eta_minutes <= max_eta_minutes
        ]
        total = len(summaries)
        paged = summaries[offset : offset + limit]
        return RestaurantListResponse(items=paged, total=total, limit=limit, offset=offset)

    async def get_restaurant(
        self, restaurant_id: str, *, user: dict[str, Any] | None = None
    ) -> RestaurantSummary:
        doc = await self.repo.get_restaurant(restaurant_id)
        if doc is None:
            raise AppError("Restaurant not found.", status.HTTP_404_NOT_FOUND)
        return _to_restaurant_summary(doc, user=user)

    async def get_menu(
        self,
        restaurant_id: str,
        *,
        veg_type: str | None = None,
        jain_friendly: bool | None = None,
        max_spice: int | None = None,
        max_price: float | None = None,
        exclude_allergens: list[str] | None = None,
        available_only: bool | None = None,
        limit: int = 50,
        offset: int = 0,
        user: dict[str, Any] | None = None,
    ) -> MenuListResponse:
        restaurant = await self.repo.get_restaurant(restaurant_id)
        if restaurant is None:
            raise AppError("Restaurant not found.", status.HTTP_404_NOT_FOUND)

        if available_only is True and restaurant.get("is_open") is not True:
            return MenuListResponse(
                restaurant=_to_restaurant_summary(restaurant, user=user),
                items=[],
                total=0,
                limit=limit,
                offset=offset,
            )

        cleaned_allergens = (
            normalize_allergen_list(exclude_allergens) if exclude_allergens else None
        )
        dishes, total = await self.repo.get_menu(
            restaurant_id,
            veg_type=veg_type,
            jain_friendly=jain_friendly,
            max_spice=max_spice,
            max_price=max_price,
            exclude_allergens=cleaned_allergens,
            available_only=available_only,
            limit=limit,
            offset=offset,
        )
        items = [
            _to_dish_response(d, restaurant=restaurant, user=user) for d in dishes
        ]
        return MenuListResponse(
            restaurant=_to_restaurant_summary(restaurant, user=user),
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_dish(
        self, dish_id: str, *, user: dict[str, Any] | None = None
    ) -> DishResponse:
        dish = await self.repo.get_dish(dish_id)
        if dish is None:
            raise AppError("Dish not found.", status.HTTP_404_NOT_FOUND)
        restaurant = await self.repo.get_restaurant(dish["restaurant_id"])
        if restaurant is None:
            raise AppError("Restaurant not found.", status.HTTP_404_NOT_FOUND)
        return _to_dish_response(dish, restaurant=restaurant, user=user)
