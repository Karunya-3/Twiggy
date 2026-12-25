"""Authenticated shopping cart and order confirmation routes."""

from fastapi import APIRouter, Depends, status

from app.api.deps import (
    get_cart_service,
    get_confirmation_service,
    get_current_user,
)
from app.schemas.cart import (
    CartItemAddRequest,
    CartItemUpdateRequest,
    CartResponse,
    ConfirmationResponse,
)
from app.services.cart_service import CartService
from app.services.confirmation_service import ConfirmationService

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
async def view_cart(
    user: dict = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    return await service.view_cart(user)


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_200_OK)
async def add_cart_item(
    payload: CartItemAddRequest,
    user: dict = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    return await service.add_item(user, payload.dish_id, payload.quantity)


@router.patch("/items/{dish_id}", response_model=CartResponse)
async def update_cart_item(
    dish_id: str,
    payload: CartItemUpdateRequest,
    user: dict = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    return await service.update_quantity(user, dish_id, payload.quantity)


@router.delete("/items/{dish_id}", response_model=CartResponse)
async def remove_cart_item(
    dish_id: str,
    user: dict = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    return await service.remove_item(user, dish_id)


@router.delete("", response_model=CartResponse)
async def clear_cart(
    user: dict = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    return await service.clear_cart(user)


@router.post("/confirm", response_model=ConfirmationResponse)
async def confirm_cart(
    user: dict = Depends(get_current_user),
    service: ConfirmationService = Depends(get_confirmation_service),
) -> ConfirmationResponse:
    return await service.create_confirmation(user)
