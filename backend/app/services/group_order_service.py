"""Service for shared-link group ordering."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import status

from app.core.exceptions import AppError
from app.core.security import generate_secure_id
from app.repositories.cart_repo import CartRepository
from app.repositories.confirmation_repo import ConfirmationRepository
from app.repositories.group_order_repo import GroupOrderRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.schemas.group_order import GroupOrderItemResponse, GroupOrderResponse
from app.services.safety_service import validate_dish_for_user


def _to_group_response(doc: dict[str, Any]) -> GroupOrderResponse:
    return GroupOrderResponse(
        group_id=doc["group_id"],
        share_token=doc["share_token"],
        share_path=f"/group/{doc['share_token']}",
        host_user_id=doc["host_user_id"],
        host_name=doc["host_name"],
        title=doc["title"],
        status=doc["status"],
        items=[GroupOrderItemResponse(**i) for i in doc.get("items", [])],
        total_price=float(doc.get("total_price", 0.0)),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


class GroupOrderService:
    def __init__(
        self,
        group_repo: GroupOrderRepository,
        restaurant_repo: RestaurantRepository,
        cart_repo: CartRepository,
        confirmation_repo: ConfirmationRepository,
    ) -> None:
        self.group_repo = group_repo
        self.restaurant_repo = restaurant_repo
        self.cart_repo = cart_repo
        self.confirmation_repo = confirmation_repo

    async def create_group_order(
        self, host_user: dict[str, Any], title: str
    ) -> GroupOrderResponse:
        now = datetime.now(timezone.utc)
        doc = {
            "group_id": generate_secure_id("grp_", nbytes=10),
            "share_token": generate_secure_id("shr_", nbytes=16),
            "host_user_id": host_user["user_id"],
            "host_name": host_user["name"],
            "title": title.strip(),
            "status": "OPEN",
            "items": [],
            "total_price": 0.0,
            "created_at": now,
            "updated_at": now,
        }
        await self.group_repo.create(doc)
        return _to_group_response(doc)

    async def get_group_order(self, share_token: str) -> GroupOrderResponse:
        doc = await self.group_repo.get_by_share_token(share_token)
        if doc is None:
            raise AppError("Group order not found.", status.HTTP_404_NOT_FOUND)
        return _to_group_response(doc)

    async def add_participant_item(
        self,
        *,
        share_token: str,
        participant_name: str,
        dish_id: str,
        quantity: int,
    ) -> GroupOrderResponse:
        doc = await self.group_repo.get_by_share_token(share_token)
        if doc is None:
            raise AppError("Group order not found.", status.HTTP_404_NOT_FOUND)
        if doc["status"] != "OPEN":
            raise AppError("This group order is already closed.", status.HTTP_409_CONFLICT)

        dish = await self.restaurant_repo.get_dish(dish_id)
        if dish is None:
            raise AppError("Dish not found.", status.HTTP_404_NOT_FOUND)
        restaurant = await self.restaurant_repo.get_restaurant(str(dish["restaurant_id"]))
        if restaurant is None or restaurant.get("is_open") is not True:
            raise AppError("Restaurant is currently closed.", status.HTTP_400_BAD_REQUEST)
        if dish.get("availability") is False:
            raise AppError("Dish is currently unavailable.", status.HTTP_400_BAD_REQUEST)

        unit_price = round(float(dish["price"]), 2)
        items = list(doc.get("items", []))
        clean_name = participant_name.strip()

        merged = False
        for item in items:
            if item["dish_id"] == dish_id and item["participant_name"].lower() == clean_name.lower():
                item["quantity"] = int(item["quantity"]) + quantity
                item["unit_price"] = unit_price
                item["subtotal"] = round(unit_price * item["quantity"], 2)
                merged = True
                break

        if not merged:
            items.append(
                {
                    "participant_name": clean_name,
                    "dish_id": dish["id"],
                    "restaurant_id": str(dish["restaurant_id"]),
                    "dish_name": dish["name"],
                    "unit_price": unit_price,
                    "quantity": quantity,
                    "subtotal": round(unit_price * quantity, 2),
                }
            )

        total_price = round(sum(float(i["subtotal"]) for i in items), 2)
        updated = await self.group_repo.update_items(
            share_token,
            items=items,
            total_price=total_price,
            updated_at=datetime.now(timezone.utc),
        )
        if updated is None:
            raise AppError("Group order could not be updated.", status.HTTP_409_CONFLICT)
        return _to_group_response(updated)

    async def move_to_host_cart(
        self, share_token: str, host_user: dict[str, Any]
    ) -> dict[str, Any]:
        """Host imports all group items into their cart with full safety revalidation."""
        doc = await self.group_repo.get_by_share_token(share_token)
        if doc is None:
            raise AppError("Group order not found.", status.HTTP_404_NOT_FOUND)
        if doc["host_user_id"] != host_user["user_id"]:
            raise AppError("Only the group order host can checkout.", status.HTTP_403_FORBIDDEN)
        if not doc.get("items"):
            raise AppError("Group order has no items yet.", status.HTTP_400_BAD_REQUEST)

        # Aggregate quantities by dish_id and enforce host safety rules
        aggregated: dict[str, int] = {}
        for item in doc["items"]:
            did = item["dish_id"]
            aggregated[did] = aggregated.get(did, 0) + int(item["quantity"])

        cart_items: list[dict[str, Any]] = []
        restaurant_ids: list[str] = []
        total_price = 0.0

        for did, qty in aggregated.items():
            dish = await self.restaurant_repo.get_dish(did)
            if dish is None:
                raise AppError(f"Dish '{did}' no longer exists.", status.HTTP_404_NOT_FOUND)
            rid = str(dish["restaurant_id"])
            rest = await self.restaurant_repo.get_restaurant(rid)
            safety = validate_dish_for_user(user=host_user, restaurant=rest, dish=dish)
            if not safety.allowed:
                raise AppError(
                    f"Safety check failed for {dish['name']}: {'; '.join(safety.reasons)}",
                    status.HTTP_400_BAD_REQUEST,
                )
            if rid not in restaurant_ids:
                restaurant_ids.append(rid)
            unit_price = round(float(dish["price"]), 2)
            subtotal = round(unit_price * qty, 2)
            total_price = round(total_price + subtotal, 2)
            cart_items.append(
                {
                    "dish_id": dish["id"],
                    "restaurant_id": rid,
                    "dish_name": dish["name"],
                    "unit_price": unit_price,
                    "quantity": qty,
                    "subtotal": subtotal,
                }
            )

        now = datetime.now(timezone.utc)
        primary_rest = restaurant_ids[0] if restaurant_ids else None
        saved_cart = await self.cart_repo.save_cart(
            host_user["user_id"],
            primary_rest,
            cart_items,
            total_price,
            now,
            restaurant_ids=restaurant_ids,
        )
        await self.confirmation_repo.invalidate_user_confirmations(host_user["user_id"])
        await self.group_repo.mark_checked_out(share_token, host_user["user_id"], now)
        return saved_cart
