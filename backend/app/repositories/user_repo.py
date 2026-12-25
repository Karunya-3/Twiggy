"""Repository for user accounts and profiles."""

from __future__ import annotations

from typing import Any
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import USERS_COLLECTION


class UserRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[USERS_COLLECTION]

    async def get_by_email(self, email: str) -> dict[str, Any] | None:
        return await self.col.find_one({"email": email.strip().lower()})

    async def get_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        return await self.col.find_one({"user_id": user_id})

    async def create_user(self, doc: dict[str, Any]) -> dict[str, Any]:
        await self.col.insert_one(doc)
        return doc

    async def update_profile(
        self, user_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        if not updates:
            return await self.get_by_user_id(user_id)
        return await self.col.find_one_and_update(
            {"user_id": user_id},
            {"$set": updates},
            return_document=ReturnDocument.AFTER,
        )
