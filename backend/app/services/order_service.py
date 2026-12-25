"""Order lifecycle management with strict state transitions and per-user isolation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import status

from app.core.audit import log_audit_event
from app.core.exceptions import AppError
from app.core.security import generate_secure_id
from app.repositories.cart_repo import CartRepository
from app.repositories.order_repo import OrderRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.schemas.cart import CartItemResponse
from app.schemas.order import (
    OrderEventResponse,
    OrderListResponse,
    OrderResponse,
    OrderTrackResponse,
)
from app.services.confirmation_service import ConfirmationService
from app.services.safety_service import validate_budget, validate_dish_for_user

CANCELLABLE_STATUSES = ["PLACED", "ACCEPTED"]


def to_order_response(doc: dict[str, Any]) -> OrderResponse:
    return OrderResponse(
        order_id=doc["order_id"],
        user_id=doc["user_id"],
        restaurant_id=doc["restaurant_id"],
        items=[CartItemResponse(**i) for i in doc.get("items", [])],
        total_price=float(doc["total_price"]),
        status=doc["status"],
        delivery_address=doc["delivery_address"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


class OrderService:
    def __init__(
        self,
        order_repo: OrderRepository,
        cart_repo: CartRepository,
        restaurant_repo: RestaurantRepository,
        confirmation_service: ConfirmationService,
    ) -> None:
        self.order_repo = order_repo
        self.cart_repo = cart_repo
        self.restaurant_repo = restaurant_repo
        self.confirmation_service = confirmation_service

    async def create_order(
        self,
        *,
        user: dict[str, Any],
        confirmation_id: str,
        delivery_address: str | None = None,
    ) -> OrderResponse:
        user_id = user["user_id"]
        consumed = await self.confirmation_service.consume_confirmation(
            user_id, confirmation_id
        )

        snapshot_items = consumed.get("cart_snapshot", [])
        if not snapshot_items:
            raise AppError("Confirmed cart snapshot is empty.", status.HTTP_400_BAD_REQUEST)

        restaurant_id = str(consumed["restaurant_id"])
        restaurant_cache: dict[str, dict[str, Any] | None] = {}
        total_price = 0.0
        verified_items: list[dict[str, Any]] = []

        for item in snapshot_items:
            dish = await self.restaurant_repo.get_dish(item["dish_id"])
            item_rest_id = str(dish["restaurant_id"]) if dish else str(item.get("restaurant_id") or restaurant_id)
            if item_rest_id not in restaurant_cache:
                restaurant_cache[item_rest_id] = await self.restaurant_repo.get_restaurant(item_rest_id)
            safety = validate_dish_for_user(
                user=user, restaurant=restaurant_cache[item_rest_id], dish=dish
            )
            if not safety.allowed:
                raise AppError("; ".join(safety.reasons), status.HTTP_400_BAD_REQUEST)
            unit_price = round(float(dish["price"]), 2)
            qty = int(item["quantity"])
            subtotal = round(unit_price * qty, 2)
            total_price = round(total_price + subtotal, 2)
            verified_items.append(
                {
                    "dish_id": dish["id"],
                    "restaurant_id": item_rest_id,
                    "dish_name": dish["name"],
                    "unit_price": unit_price,
                    "quantity": qty,
                    "subtotal": subtotal,
                }
            )

        budget_errors = validate_budget(user, total_price)
        if budget_errors:
            raise AppError("; ".join(budget_errors), status.HTTP_400_BAD_REQUEST)

        address = (delivery_address or user.get("address") or user.get("city") or "").strip()
        if not address:
            raise AppError("Delivery address is required.", status.HTTP_400_BAD_REQUEST)

        now = datetime.now(timezone.utc)
        order_id = generate_secure_id("ord_", nbytes=12)
        order_doc = {
            "order_id": order_id,
            "user_id": user_id,
            "restaurant_id": restaurant_id,
            "items": verified_items,
            "total_price": total_price,
            "status": "PLACED",
            "delivery_address": address,
            "created_at": now,
            "updated_at": now,
        }
        await self.order_repo.create_order(order_doc)
        await self.order_repo.add_event(order_id, "PLACED", "Order placed by customer.", now)
        await self.cart_repo.clear_cart(user_id, now)

        log_audit_event("order.created", user_id=user_id, resource_id=order_id)
        return to_order_response(order_doc)

    async def get_order(self, order_id: str, user_id: str) -> OrderResponse:
        doc = await self.order_repo.get_order(order_id, user_id)
        if doc is None:
            raise AppError("Order not found.", status.HTTP_404_NOT_FOUND)
        return to_order_response(doc)

    async def list_orders(
        self, user_id: str, *, limit: int = 20, offset: int = 0
    ) -> OrderListResponse:
        docs, total = await self.order_repo.list_orders(
            user_id, limit=limit, offset=offset
        )
        return OrderListResponse(
            items=[to_order_response(d) for d in docs],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def cancel_order(self, order_id: str, user_id: str) -> OrderResponse:
        existing = await self.order_repo.get_order(order_id, user_id)
        if existing is None:
            raise AppError("Order not found.", status.HTTP_404_NOT_FOUND)

        if existing["status"] not in CANCELLABLE_STATUSES:
            raise AppError(
                f"Order in status '{existing['status']}' cannot be cancelled.",
                status.HTTP_409_CONFLICT,
            )

        now = datetime.now(timezone.utc)
        updated = await self.order_repo.transition_status_atomic(
            order_id,
            allowed_from=CANCELLABLE_STATUSES,
            to_status="CANCELLED",
            updated_at=now,
            user_id=user_id,
        )
        if updated is None:
            raise AppError(
                "Order status changed concurrently and can no longer be cancelled.",
                status.HTTP_409_CONFLICT,
            )

        await self.order_repo.add_event(
            order_id, "CANCELLED", "Order cancelled by customer.", now
        )
        log_audit_event("order.cancelled", user_id=user_id, resource_id=order_id)
        return to_order_response(updated)

    async def track_order(self, order_id: str, user_id: str) -> OrderTrackResponse:
        order = await self.get_order(order_id, user_id)
        events = await self.order_repo.list_events(order_id)
        return OrderTrackResponse(
            order=order,
            events=[
                OrderEventResponse(
                    order_id=e["order_id"],
                    status=e["status"],
                    message=e["message"],
                    created_at=e["created_at"],
                )
                for e in events
            ],
        )
