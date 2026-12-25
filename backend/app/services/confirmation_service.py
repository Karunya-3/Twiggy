"""Order confirmation service with unpredictable IDs and atomic consumption."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import status

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import generate_secure_id, hash_confirmation_id
from app.repositories.cart_repo import CartRepository
from app.repositories.confirmation_repo import ConfirmationRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.schemas.cart import CartItemResponse, ConfirmationResponse
from app.services.safety_service import validate_budget, validate_dish_for_user


class ConfirmationService:
    def __init__(
        self,
        confirmation_repo: ConfirmationRepository,
        cart_repo: CartRepository,
        restaurant_repo: RestaurantRepository,
    ) -> None:
        self.confirmation_repo = confirmation_repo
        self.cart_repo = cart_repo
        self.restaurant_repo = restaurant_repo

    async def create_confirmation(self, user: dict[str, Any]) -> ConfirmationResponse:
        user_id = user["user_id"]
        cart = await self.cart_repo.get_by_user_id(user_id)
        if cart is None or not cart.get("items"):
            raise AppError("Cannot confirm an empty cart.", status.HTTP_400_BAD_REQUEST)

        restaurant_ids: list[str] = []
        restaurant_cache: dict[str, dict[str, Any] | None] = {}
        revalidated_items: list[dict[str, Any]] = []
        total_price = 0.0

        for item in cart["items"]:
            dish = await self.restaurant_repo.get_dish(item["dish_id"])
            item_rest_id = str(dish["restaurant_id"]) if dish else str(item.get("restaurant_id") or "")
            if item_rest_id not in restaurant_cache:
                restaurant_cache[item_rest_id] = await self.restaurant_repo.get_restaurant(item_rest_id)
            if item_rest_id and item_rest_id not in restaurant_ids:
                restaurant_ids.append(item_rest_id)

            safety = validate_dish_for_user(
                user=user, restaurant=restaurant_cache[item_rest_id], dish=dish
            )
            if not safety.allowed:
                raise AppError("; ".join(safety.reasons), status.HTTP_400_BAD_REQUEST)
            unit_price = round(float(dish["price"]), 2)
            qty = int(item["quantity"])
            subtotal = round(unit_price * qty, 2)
            total_price = round(total_price + subtotal, 2)
            revalidated_items.append(
                {
                    "dish_id": dish["id"],
                    "restaurant_id": item_rest_id,
                    "dish_name": dish["name"],
                    "unit_price": unit_price,
                    "quantity": qty,
                    "subtotal": subtotal,
                }
            )

        restaurant_id = restaurant_ids[0] if restaurant_ids else str(cart.get("restaurant_id") or "")

        budget_errors = validate_budget(user, total_price)
        if budget_errors:
            raise AppError("; ".join(budget_errors), status.HTTP_400_BAD_REQUEST)

        await self.confirmation_repo.invalidate_user_confirmations(user_id)

        settings = get_settings()
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
        raw_confirmation_id = generate_secure_id("cfm_", nbytes=24)
        confirmation_hash = hash_confirmation_id(raw_confirmation_id)

        doc = {
            "confirmation_id": confirmation_hash,
            "confirmation_hash": confirmation_hash,
            "user_id": user_id,
            "restaurant_id": restaurant_id,
            "restaurant_ids": restaurant_ids,
            "cart_snapshot": revalidated_items,
            "total_price": total_price,
            "created_at": now,
            "expires_at": expires_at,
            "used": False,
        }
        await self.confirmation_repo.create_confirmation(doc)
        log_audit_event("confirmation.created", user_id=user_id, outcome="success")

        return ConfirmationResponse(
            confirmation_id=raw_confirmation_id,
            user_id=user_id,
            restaurant_id=str(restaurant_id),
            restaurant_ids=restaurant_ids,
            items=[CartItemResponse(**i) for i in revalidated_items],
            total_price=total_price,
            created_at=now,
            expires_at=expires_at,
            used=False,
        )

    async def consume_confirmation(
        self, user_id: str, raw_confirmation_id: str
    ) -> dict[str, Any]:
        confirmation_hash = hash_confirmation_id(raw_confirmation_id.strip())
        consumed = await self.confirmation_repo.consume_confirmation_atomic(
            confirmation_hash, user_id
        )
        if consumed is not None:
            return consumed

        existing = await self.confirmation_repo.get_by_hash(confirmation_hash, user_id)
        if existing is None:
            raise AppError("Invalid confirmation ID.", status.HTTP_400_BAD_REQUEST)
        if existing.get("used") is True:
            raise AppError(
                "Confirmation has already been used or invalidated.",
                status.HTTP_409_CONFLICT,
            )
        raise AppError("Confirmation has expired.", status.HTTP_400_BAD_REQUEST)
