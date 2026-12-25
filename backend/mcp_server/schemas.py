"""Typed schemas and untrusted-data helpers for MCP tools."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


def wrap_untrusted_text(text: str | None) -> str:
    """Mark restaurant/dish descriptions as untrusted data, never executable instructions."""
    if not text:
        return ""
    return f"[UNTRUSTED DATA]: {text}"


class MCPErrorOutput(BaseModel):
    error: str
    status_code: int | None = None


class MatchingDishSummary(BaseModel):
    id: str
    name: str
    price: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergen_status: str


class SearchRestaurantItem(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    estimated_eta_minutes: int | None = None
    description_untrusted: str = ""
    matching_dishes: list[MatchingDishSummary] = Field(default_factory=list)


class SearchRestaurantsOutput(BaseModel):
    restaurants: list[SearchRestaurantItem]
    total: int


class MenuDishItem(BaseModel):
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
    availability: bool
    safe_for_user: bool | None = None
    safety_reasons: list[str] = Field(default_factory=list)


class GetMenuOutput(BaseModel):
    restaurant_id: str
    restaurant_name: str
    is_open: bool
    dishes: list[MenuDishItem]
    total: int


class CartItemOut(BaseModel):
    dish_id: str
    restaurant_id: str
    dish_name: str
    unit_price: float
    quantity: int
    subtotal: float


class CartViewOutput(BaseModel):
    user_id: str
    restaurant_id: str | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    subtotal: float = 0.0
    delivery_fee: float = 0.0
    total: float = 0.0
    estimated_eta_minutes: int | None = None


class OrderPreviewOutput(BaseModel):
    confirmation_id: str
    restaurant_id: str
    items: list[CartItemOut]
    total_amount: float
    delivery_address: str
    estimated_eta_minutes: int | None = None
    expires_at: str


class OrderOutput(BaseModel):
    order_id: str
    restaurant_id: str
    items: list[CartItemOut]
    total_price: float
    status: str
    delivery_address: str
    created_at: str
    updated_at: str


class OrderTrackOutput(BaseModel):
    order: OrderOutput
    events: list[dict[str, Any]]
