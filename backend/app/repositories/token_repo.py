"""Repository for revoked JWT token tracking."""

from __future__ import annotations

from datetime import datetime
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.database.collections import REVOKED_TOKENS_COLLECTION


class TokenRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[REVOKED_TOKENS_COLLECTION]

    async def revoke(self, jti: str, user_id: str, expires_at: datetime) -> None:
        try:
            await self.col.insert_one(
                {"jti": jti, "user_id": user_id, "expires_at": expires_at}
            )
        except DuplicateKeyError:
            pass

    async def is_revoked(self, jti: str) -> bool:
        doc = await self.col.find_one({"jti": jti}, {"_id": 1})
        return doc is not None
