"""Repository for persistent per-user preference memory."""

from __future__ import annotations

from typing import Any
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import USER_PREFERENCES_COLLECTION


class PreferenceRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[USER_PREFERENCES_COLLECTION]

    async def get_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        return await self.col.find_one({"user_id": user_id})

    async def upsert_preferences(
        self, user_id: str, doc: dict[str, Any]
    ) -> dict[str, Any]:
        updated = await self.col.find_one_and_update(
            {"user_id": user_id},
            {"$set": doc},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return updated  # type: ignore[return-value]
