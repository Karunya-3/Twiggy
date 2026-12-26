"""Pydantic schemas for shared-link group orders."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class GroupOrderCreateRequest(BaseModel):
    title: str = Field(default="Group Order", min_length=1, max_length=100)


class GroupOrderAddItemRequest(BaseModel):
    participant_name: str = Field(..., min_length=1, max_length=60)
    dish_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=1, le=20)


class GroupOrderItemResponse(BaseModel):
    participant_name: str
    dish_id: str
    restaurant_id: str
    dish_name: str
    unit_price: float
    quantity: int
    subtotal: float


class GroupOrderResponse(BaseModel):
    group_id: str
    share_token: str
    share_path: str
    host_user_id: str
    host_name: str
    title: str
    status: str
    items: list[GroupOrderItemResponse] = Field(default_factory=list)
    total_price: float = 0.0
    created_at: datetime
    updated_at: datetime
