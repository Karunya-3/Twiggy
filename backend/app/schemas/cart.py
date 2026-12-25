"""Pydantic schemas for cart management and order confirmation."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class CartItemAddRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=1, le=50)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=50)


class CartItemResponse(BaseModel):
    dish_id: str
    restaurant_id: str
    dish_name: str
    unit_price: float
    quantity: int
    subtotal: float


class CartResponse(BaseModel):
    user_id: str
    restaurant_id: str | None = None
    restaurant_ids: list[str] = Field(default_factory=list)
    items: list[CartItemResponse] = Field(default_factory=list)
    total_price: float = 0.0
    updated_at: datetime | None = None


class ConfirmationResponse(BaseModel):
    confirmation_id: str
    user_id: str
    restaurant_id: str
    restaurant_ids: list[str] = Field(default_factory=list)
    items: list[CartItemResponse]
    total_price: float
    created_at: datetime
    expires_at: datetime
    used: bool = False
