"""MongoDB conversation persistence with ownership checks, redaction, and compaction."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pymongo import DESCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.security import generate_secure_id
from app.database.collections import CONVERSATIONS_COLLECTION

SENSITIVE_KEYS = {"token", "access_token", "authorization", "password", "jwt_secret"}


def sanitize_for_storage(value: Any) -> Any:
    """Recursively redact sensitive keys so tokens/secrets are never persisted."""
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in SENSITIVE_KEYS else sanitize_for_storage(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [sanitize_for_storage(v) for v in value]
    return value


class ConversationManager:
    """Manages per-user conversation history and multi-turn context in MongoDB."""

    def __init__(self, db: AsyncDatabase) -> None:
        self.col = db[CONVERSATIONS_COLLECTION]

    async def get_or_create(
        self, user_id: str, conversation_id: str | None = None
    ) -> dict[str, Any]:
        """Load an owned conversation or create a new one."""
        if conversation_id:
            existing = await self.col.find_one(
                {"conversation_id": conversation_id, "user_id": user_id}
            )
            if existing is not None:
                return existing

        now = datetime.now(timezone.utc)
        cid = conversation_id or generate_secure_id("conv_", nbytes=12)
        doc: dict[str, Any] = {
            "conversation_id": cid,
            "user_id": user_id,
            "summary": "",
            "messages": [],
            "context": {
                "last_restaurants": [],
                "last_dishes": [],
                "last_cart_items": [],
                "active_confirmation_id": None,
                "last_order_id": None,
            },
            "created_at": now,
            "updated_at": now,
        }
        await self.col.insert_one(doc)
        return doc

    async def list_conversations(
        self, user_id: str, *, limit: int = 20
    ) -> list[dict[str, Any]]:
        cursor = (
            self.col.find({"user_id": user_id})
            .sort([("updated_at", DESCENDING)])
            .limit(limit)
        )
        return await cursor.to_list(length=limit)

    async def get_conversation(
        self, user_id: str, conversation_id: str
    ) -> dict[str, Any] | None:
        return await self.col.find_one(
            {"conversation_id": conversation_id, "user_id": user_id}
        )

    async def append_entries(
        self,
        *,
        user_id: str,
        conversation_id: str,
        new_messages: list[dict[str, Any]],
        context_updates: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append sanitized messages, compact older history if needed, and update context."""
        doc = await self.get_or_create(user_id, conversation_id)
        max_msgs = get_settings().CONVERSATION_MAX_MESSAGES

        sanitized_new = [
            {
                "role": m.get("role", "assistant"),
                "content": m.get("content", ""),
                "tool_call_name": m.get("tool_call_name"),
                "tool_arguments": sanitize_for_storage(m.get("tool_arguments")),
                "tool_result": sanitize_for_storage(m.get("tool_result")),
                "timestamp": m.get("timestamp") or datetime.now(timezone.utc),
            }
            for m in new_messages
        ]

        messages = list(doc.get("messages", [])) + sanitized_new
        summary = str(doc.get("summary", ""))

        if len(messages) > max_msgs:
            overflow = messages[:-max_msgs]
            messages = messages[-max_msgs:]
            snippets = [
                f"{m['role']}: {str(m.get('content', ''))[:120]}"
                for m in overflow
                if m.get("content")
            ]
            if snippets:
                joined = " | ".join(snippets)
                summary = (f"{summary} | {joined}" if summary else joined)[-1500:]

        context = dict(doc.get("context", {}))
        if context_updates:
            context.update(sanitize_for_storage(context_updates))

        now = datetime.now(timezone.utc)
        updated = await self.col.find_one_and_update(
            {"conversation_id": conversation_id, "user_id": user_id},
            {
                "$set": {
                    "messages": messages,
                    "summary": summary,
                    "context": context,
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return updated or doc
