"""Shopping cart service with deterministic safety, price, and single-restaurant enforcement."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import status

from app.core.audit import log_audit_event
from app.core.exceptions import AppError
from app.repositories.cart_repo import CartRepository
from app.repositories.confirmation_repo import ConfirmationRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.schemas.cart import CartItemResponse, CartResponse
from app.services.safety_service import validate_dish_for_user


def _to_cart_response(doc: dict[str, Any] | None, user_id: str) -> CartResponse:
    if doc is None:
        return CartResponse(
            user_id=user_id, restaurant_id=None, restaurant_ids=[], items=[], total_price=0.0
        )
    items = [CartItemResponse(**item) for item in doc.get("items", [])]
    rest_ids = list(doc.get("restaurant_ids") or ([doc["restaurant_id"]] if doc.get("restaurant_id") else []))
    return CartResponse(
        user_id=user_id,
        restaurant_id=doc.get("restaurant_id"),
        restaurant_ids=rest_ids,
        items=items,
        total_price=float(doc.get("total_price", 0.0)),
        updated_at=doc.get("updated_at"),
    )


class CartService:
    def __init__(
        self,
        cart_repo: CartRepository,
        restaurant_repo: RestaurantRepository,
        confirmation_repo: ConfirmationRepository,
    ) -> None:
        self.cart_repo = cart_repo
        self.restaurant_repo = restaurant_repo
        self.confirmation_repo = confirmation_repo

    async def _revalidate_items(
        self, user: dict[str, Any], raw_items: list[dict[str, Any]]
    ) -> tuple[str | None, list[str], list[dict[str, Any]], float]:
        """Revalidate all items against live DB prices, availability, diet, and allergens."""
        if not raw_items:
            return None, [], [], 0.0

        validated: list[dict[str, Any]] = []
        restaurant_ids: list[str] = []
        total = 0.0

        for entry in raw_items:
            dish_id = entry["dish_id"]
            qty = int(entry["quantity"])
            if qty < 1 or qty > 50:
                raise AppError("Quantity must be between 1 and 50.", status.HTTP_400_BAD_REQUEST)

            dish = await self.restaurant_repo.get_dish(dish_id)
            if dish is None:
                raise AppError(f"Dish '{dish_id}' not found.", status.HTTP_404_NOT_FOUND)

            rest_id = str(dish["restaurant_id"])
            if rest_id not in restaurant_ids:
                restaurant_ids.append(rest_id)

            restaurant = await self.restaurant_repo.get_restaurant(rest_id)
            safety = validate_dish_for_user(user=user, restaurant=restaurant, dish=dish)
            if not safety.allowed:
                raise AppError("; ".join(safety.reasons), status.HTTP_400_BAD_REQUEST)

            unit_price = round(float(dish["price"]), 2)
            subtotal = round(unit_price * qty, 2)
            total = round(total + subtotal, 2)
            validated.append(
                {
                    "dish_id": dish["id"],
                    "restaurant_id": rest_id,
                    "dish_name": dish["name"],
                    "unit_price": unit_price,
                    "quantity": qty,
                    "subtotal": subtotal,
                }
            )

        primary_rest = restaurant_ids[0] if restaurant_ids else None
        return primary_rest, restaurant_ids, validated, total

    async def view_cart(self, user: dict[str, Any]) -> CartResponse:
        doc = await self.cart_repo.get_by_user_id(user["user_id"])
        return _to_cart_response(doc, user["user_id"])

    async def add_item(
        self, user: dict[str, Any], dish_id: str, quantity: int
    ) -> CartResponse:
        user_id = user["user_id"]
        existing = await self.cart_repo.get_by_user_id(user_id)
        items = list(existing.get("items", [])) if existing else []

        updated = False
        for item in items:
            if item["dish_id"] == dish_id:
                item["quantity"] = int(item["quantity"]) + quantity
                updated = True
                break
        if not updated:
            items.append({"dish_id": dish_id, "quantity": quantity})

        restaurant_id, restaurant_ids, validated, total = await self._revalidate_items(user, items)
        now = datetime.now(timezone.utc)
        saved = await self.cart_repo.save_cart(
            user_id, restaurant_id, validated, total, now, restaurant_ids=restaurant_ids
        )
        await self.confirmation_repo.invalidate_user_confirmations(user_id)
        log_audit_event("cart.add_item", user_id=user_id, resource_id=dish_id)
        return _to_cart_response(saved, user_id)

    async def update_quantity(
        self, user: dict[str, Any], dish_id: str, quantity: int
    ) -> CartResponse:
        user_id = user["user_id"]
        existing = await self.cart_repo.get_by_user_id(user_id)
        items = list(existing.get("items", [])) if existing else []
        if not any(i["dish_id"] == dish_id for i in items):
            raise AppError("Dish not found in cart.", status.HTTP_404_NOT_FOUND)

        for item in items:
            if item["dish_id"] == dish_id:
                item["quantity"] = quantity

        restaurant_id, restaurant_ids, validated, total = await self._revalidate_items(user, items)
        now = datetime.now(timezone.utc)
        saved = await self.cart_repo.save_cart(
            user_id, restaurant_id, validated, total, now, restaurant_ids=restaurant_ids
        )
        await self.confirmation_repo.invalidate_user_confirmations(user_id)
        log_audit_event("cart.update_quantity", user_id=user_id, resource_id=dish_id)
        return _to_cart_response(saved, user_id)

    async def remove_item(self, user: dict[str, Any], dish_id: str) -> CartResponse:
        user_id = user["user_id"]
        existing = await self.cart_repo.get_by_user_id(user_id)
        items = list(existing.get("items", [])) if existing else []
        new_items = [i for i in items if i["dish_id"] != dish_id]
        if len(new_items) == len(items):
            raise AppError("Dish not found in cart.", status.HTTP_404_NOT_FOUND)

        restaurant_id, restaurant_ids, validated, total = await self._revalidate_items(user, new_items)
        now = datetime.now(timezone.utc)
        saved = await self.cart_repo.save_cart(
            user_id, restaurant_id, validated, total, now, restaurant_ids=restaurant_ids
        )
        await self.confirmation_repo.invalidate_user_confirmations(user_id)
        log_audit_event("cart.remove_item", user_id=user_id, resource_id=dish_id)
        return _to_cart_response(saved, user_id)

    async def clear_cart(self, user: dict[str, Any]) -> CartResponse:
        user_id = user["user_id"]
        now = datetime.now(timezone.utc)
        saved = await self.cart_repo.clear_cart(user_id, now)
        await self.confirmation_repo.invalidate_user_confirmations(user_id)
        log_audit_event("cart.clear", user_id=user_id)
        return _to_cart_response(saved, user_id)
