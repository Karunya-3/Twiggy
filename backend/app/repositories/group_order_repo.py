"""Repository for shared-link group orders."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import GROUP_ORDERS_COLLECTION


class GroupOrderRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[GROUP_ORDERS_COLLECTION]

    async def create(self, doc: dict[str, Any]) -> dict[str, Any]:
        await self.col.insert_one(doc)
        return doc

    async def get_by_share_token(self, share_token: str) -> dict[str, Any] | None:
        return await self.col.find_one({"share_token": share_token})

    async def update_items(
        self,
        share_token: str,
        *,
        items: list[dict[str, Any]],
        total_price: float,
        updated_at: datetime,
    ) -> dict[str, Any] | None:
        return await self.col.find_one_and_update(
            {"share_token": share_token, "status": "OPEN"},
            {"$set": {"items": items, "total_price": total_price, "updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )

    async def mark_checked_out(
        self, share_token: str, host_user_id: str, updated_at: datetime
    ) -> dict[str, Any] | None:
        return await self.col.find_one_and_update(
            {"share_token": share_token, "host_user_id": host_user_id, "status": "OPEN"},
            {"$set": {"status": "CHECKED_OUT", "updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )
