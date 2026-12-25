"""Pydantic schemas for restaurants, menus, dishes, and ETA estimates."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ETAResponse(BaseModel):
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int
    distance_km: float | None = None
    is_fallback_estimate: bool
    note: str


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    address: str | None = None
    cuisine: str
    lat: float | None = None
    lng: float | None = None
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    description: str
    description_untrusted: bool = True
    estimated_eta: ETAResponse | None = None


class RestaurantListResponse(BaseModel):
    items: list[RestaurantSummary]
    total: int
    limit: int
    offset: int


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    allergen_status: str
    price: float
    prep_minutes: int
    rating: float
    availability: bool = True
    safe_for_user: bool | None = None
    safety_reasons: list[str] = Field(default_factory=list)
    estimated_eta: ETAResponse | None = None


class MenuListResponse(BaseModel):
    restaurant: RestaurantSummary
    items: list[DishResponse]
    total: int
    limit: int
    offset: int
