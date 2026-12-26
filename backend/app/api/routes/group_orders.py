"""Shared-link group order routes."""

from fastapi import APIRouter, Depends, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import get_current_user, get_db
from app.repositories.cart_repo import CartRepository
from app.repositories.confirmation_repo import ConfirmationRepository
from app.repositories.group_order_repo import GroupOrderRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.schemas.cart import CartResponse
from app.schemas.group_order import (
    GroupOrderAddItemRequest,
    GroupOrderCreateRequest,
    GroupOrderResponse,
)
from app.services.group_order_service import GroupOrderService

router = APIRouter(prefix="/api/group-orders", tags=["group-orders"])


def get_group_order_service(db: AsyncDatabase = Depends(get_db)) -> GroupOrderService:
    return GroupOrderService(
        GroupOrderRepository(db),
        RestaurantRepository(db),
        CartRepository(db),
        ConfirmationRepository(db),
    )


@router.post("", response_model=GroupOrderResponse, status_code=status.HTTP_201_CREATED)
async def create_group_order(
    payload: GroupOrderCreateRequest,
    user: dict = Depends(get_current_user),
    service: GroupOrderService = Depends(get_group_order_service),
) -> GroupOrderResponse:
    return await service.create_group_order(user, payload.title)


@router.get("/{share_token}", response_model=GroupOrderResponse)
async def get_group_order(
    share_token: str,
    service: GroupOrderService = Depends(get_group_order_service),
) -> GroupOrderResponse:
    return await service.get_group_order(share_token)


@router.post("/{share_token}/items", response_model=GroupOrderResponse)
async def add_group_order_item(
    share_token: str,
    payload: GroupOrderAddItemRequest,
    service: GroupOrderService = Depends(get_group_order_service),
) -> GroupOrderResponse:
    return await service.add_participant_item(
        share_token=share_token,
        participant_name=payload.participant_name,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
    )


@router.post("/{share_token}/checkout", response_model=CartResponse)
async def checkout_group_order(
    share_token: str,
    user: dict = Depends(get_current_user),
    service: GroupOrderService = Depends(get_group_order_service),
) -> CartResponse:
    cart = await service.move_to_host_cart(share_token, user)
    return CartResponse(**cart)
