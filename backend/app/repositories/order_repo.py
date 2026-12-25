"""Repository for orders and order_events with atomic status transitions."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import ORDER_EVENTS_COLLECTION, ORDERS_COLLECTION


class OrderRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.orders = db[ORDERS_COLLECTION]
        self.events = db[ORDER_EVENTS_COLLECTION]

    async def create_order(self, doc: dict[str, Any]) -> dict[str, Any]:
        await self.orders.insert_one(doc)
        return doc

    async def get_order(self, order_id: str, user_id: str) -> dict[str, Any] | None:
        return await self.orders.find_one({"order_id": order_id, "user_id": user_id})

    async def get_order_by_id(self, order_id: str) -> dict[str, Any] | None:
        return await self.orders.find_one({"order_id": order_id})

    async def list_orders(
        self, user_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        query = {"user_id": user_id}
        total = await self.orders.count_documents(query)
        cursor = (
            self.orders.find(query)
            .sort([("created_at", DESCENDING)])
            .skip(offset)
            .limit(limit)
        )
        items = await cursor.to_list(length=limit)
        return items, total

    async def transition_status_atomic(
        self,
        order_id: str,
        *,
        allowed_from: list[str],
        to_status: str,
        updated_at: datetime,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Atomically transition order status only if current status is in allowed_from."""
        filt: dict[str, Any] = {"order_id": order_id, "status": {"$in": allowed_from}}
        if user_id is not None:
            filt["user_id"] = user_id

        return await self.orders.find_one_and_update(
            filt,
            {"$set": {"status": to_status, "updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )

    async def add_event(
        self, order_id: str, status: str, message: str, created_at: datetime
    ) -> dict[str, Any]:
        doc = {
            "order_id": order_id,
            "status": status,
            "message": message,
            "created_at": created_at,
        }
        await self.events.insert_one(doc)
        return doc

    async def list_events(self, order_id: str) -> list[dict[str, Any]]:
        cursor = self.events.find({"order_id": order_id}).sort([("created_at", ASCENDING)])
        return await cursor.to_list(length=100)
