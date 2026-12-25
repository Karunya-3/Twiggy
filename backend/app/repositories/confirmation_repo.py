"""Repository for atomic order confirmation records."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import CONFIRMATIONS_COLLECTION


class ConfirmationRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[CONFIRMATIONS_COLLECTION]

    async def create_confirmation(self, doc: dict[str, Any]) -> dict[str, Any]:
        await self.col.insert_one(doc)
        return doc

    async def consume_confirmation_atomic(
        self, confirmation_hash: str, user_id: str
    ) -> dict[str, Any] | None:
        """Atomically mark an unused, unexpired confirmation as used."""
        now = datetime.now(timezone.utc)
        return await self.col.find_one_and_update(
            {
                "confirmation_hash": confirmation_hash,
                "user_id": user_id,
                "used": False,
                "expires_at": {"$gt": now},
            },
            {"$set": {"used": True, "used_at": now}},
            return_document=ReturnDocument.AFTER,
        )

    async def get_by_hash(
        self, confirmation_hash: str, user_id: str
    ) -> dict[str, Any] | None:
        return await self.col.find_one(
            {"confirmation_hash": confirmation_hash, "user_id": user_id}
        )

    async def invalidate_user_confirmations(self, user_id: str) -> None:
        """Invalidate all unused confirmations for a user when their cart changes."""
        now = datetime.now(timezone.utc)
        await self.col.update_many(
            {"user_id": user_id, "used": False},
            {"$set": {"used": True, "invalidated_at": now}},
        )
