"""Repository for per-user shopping carts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import CARTS_COLLECTION


class CartRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[CARTS_COLLECTION]

    async def get_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        return await self.col.find_one({"user_id": user_id})

    async def save_cart(
        self,
        user_id: str,
        restaurant_id: str | None,
        items: list[dict[str, Any]],
        total_price: float,
        updated_at: datetime,
        restaurant_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        doc = await self.col.find_one_and_update(
            {"user_id": user_id},
            {
                "$set": {
                    "user_id": user_id,
                    "restaurant_id": restaurant_id,
                    "restaurant_ids": restaurant_ids if restaurant_ids is not None else ([restaurant_id] if restaurant_id else []),
                    "items": items,
                    "total_price": total_price,
                    "updated_at": updated_at,
                }
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return doc  # type: ignore[return-value]

    async def clear_cart(self, user_id: str, updated_at: datetime) -> dict[str, Any]:
        return await self.save_cart(user_id, None, [], 0.0, updated_at)
