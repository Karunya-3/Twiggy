"""Structured streaming event formatter for Genie responses and tool traces."""

from __future__ import annotations

import json
from typing import Any

from agent.conversation_manager import sanitize_for_storage


def make_event(event_type: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create a sanitized structured agent trace/stream event."""
    return {
        "type": event_type,
        "data": sanitize_for_storage(data or {}),
    }


def format_sse_event(event: dict[str, Any]) -> str:
    """Serialize a structured event as a Server-Sent Events (SSE) frame."""
    payload = json.dumps(event, default=str, ensure_ascii=False)
    return f"event: {event['type']}\ndata: {payload}\n\n"
