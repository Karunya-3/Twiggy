"""Restaurant search, menu filtering, and dish detail routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_optional_user, get_restaurant_service
from app.schemas.restaurant import (
    DishResponse,
    MenuListResponse,
    RestaurantListResponse,
    RestaurantSummary,
)
from app.services.restaurant_service import RestaurantService

router = APIRouter(prefix="/api", tags=["restaurants"])


@router.get("/restaurants", response_model=RestaurantListResponse)
async def search_restaurants(
    q: str | None = Query(default=None, max_length=100),
    city: str | None = Query(default=None, max_length=80),
    cuisine: str | None = Query(default=None, max_length=80),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    is_open: bool | None = Query(default=None),
    max_eta_minutes: int | None = Query(default=None, ge=1, le=240),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict | None = Depends(get_optional_user),
    service: RestaurantService = Depends(get_restaurant_service),
) -> RestaurantListResponse:
    return await service.search_restaurants(
        q=q,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        is_open=is_open,
        max_eta_minutes=max_eta_minutes,
        limit=limit,
        offset=offset,
        user=user,
    )


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantSummary)
async def get_restaurant(
    restaurant_id: str,
    user: dict | None = Depends(get_optional_user),
    service: RestaurantService = Depends(get_restaurant_service),
) -> RestaurantSummary:
    return await service.get_restaurant(restaurant_id, user=user)


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuListResponse)
async def get_restaurant_menu(
    restaurant_id: str,
    veg_type: str | None = Query(default=None, pattern="^(veg|egg|nonveg)$"),
    jain_friendly: bool | None = Query(default=None),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_price: float | None = Query(default=None, ge=0, le=100000),
    exclude_allergens: list[str] | None = Query(default=None),
    available_only: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict | None = Depends(get_optional_user),
    service: RestaurantService = Depends(get_restaurant_service),
) -> MenuListResponse:
    return await service.get_menu(
        restaurant_id,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        max_spice=max_spice,
        max_price=max_price,
        exclude_allergens=exclude_allergens,
        available_only=available_only,
        limit=limit,
        offset=offset,
        user=user,
    )


@router.get("/dishes/{dish_id}", response_model=DishResponse)
async def get_dish_details(
    dish_id: str,
    user: dict | None = Depends(get_optional_user),
    service: RestaurantService = Depends(get_restaurant_service),
) -> DishResponse:
    return await service.get_dish(dish_id, user=user)
