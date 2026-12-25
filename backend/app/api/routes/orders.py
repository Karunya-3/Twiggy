"""Authenticated order placement, listing, retrieval, cancellation, and tracking."""

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_current_user, get_order_service
from app.schemas.order import (
    CreateOrderRequest,
    OrderListResponse,
    OrderResponse,
    OrderTrackResponse,
)
from app.services.order_service import OrderService
from app.services.simulator_worker import schedule_order_simulation

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: CreateOrderRequest,
    user: dict = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    order = await service.create_order(
        user=user,
        confirmation_id=payload.confirmation_id,
        delivery_address=payload.delivery_address,
    )
    schedule_order_simulation(order.order_id)
    return order


@router.get("", response_model=OrderListResponse)
async def list_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    return await service.list_orders(user["user_id"], limit=limit, offset=offset)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: str,
    user: dict = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    return await service.get_order(order_id, user["user_id"])


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: str,
    user: dict = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    return await service.cancel_order(order_id, user["user_id"])


@router.get("/{order_id}/track", response_model=OrderTrackResponse)
async def track_order(
    order_id: str,
    user: dict = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderTrackResponse:
    return await service.track_order(order_id, user["user_id"])
