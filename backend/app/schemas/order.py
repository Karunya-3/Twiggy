"""Pydantic schemas for order placement, status tracking, and cancellation."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.cart import CartItemResponse

OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


class CreateOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=8, max_length=256)
    delivery_address: str | None = Field(default=None, max_length=300)


class OrderEventResponse(BaseModel):
    order_id: str
    status: OrderStatus
    message: str
    created_at: datetime


class OrderResponse(BaseModel):
    order_id: str
    user_id: str
    restaurant_id: str
    items: list[CartItemResponse]
    total_price: float
    status: OrderStatus
    delivery_address: str
    created_at: datetime
    updated_at: datetime


class OrderListResponse(BaseModel):
    items: list[OrderResponse]
    total: int
    limit: int
    offset: int


class OrderTrackResponse(BaseModel):
    order: OrderResponse
    events: list[OrderEventResponse]
