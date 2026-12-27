"""Authenticated Genie AI agent chat and conversation history routes."""

from __future__ import annotations

import asyncio
import secrets
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pymongo.asynchronous.database import AsyncDatabase

from agent.agent import GenieAgent
from agent.conversation_manager import ConversationManager
from agent.gemini_client import GeminiClient
from agent.response_formatter import format_sse_event
from agent.tool_executor import MCPToolExecutor
from app.api.deps import AuthenticatedContext, get_auth_context, get_db

router = APIRouter(prefix="/api/agent", tags=["agent"])

_CHAT_JOBS: dict[str, dict[str, Any]] = {}
_JOB_TTL_SECONDS = 600.0


def _cleanup_expired_jobs() -> None:
    now = time.monotonic()
    expired = [
        jid for jid, job in _CHAT_JOBS.items()
        if now - job["created_at"] > _JOB_TTL_SECONDS
    ]
    for jid in expired:
        _CHAT_JOBS.pop(jid, None)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=128)


def get_genie_agent(db: AsyncDatabase = Depends(get_db)) -> GenieAgent:
    return GenieAgent(
        gemini_client=GeminiClient(),
        conversation_manager=ConversationManager(db),
        tool_executor=MCPToolExecutor(),
    )


@router.post("/chat")
async def chat_stream(
    payload: ChatRequest,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    agent: GenieAgent = Depends(get_genie_agent),
) -> StreamingResponse:
    """Stream Genie agent events (SSE) for an authenticated user turn."""
    # Extract raw token from request? Wait: AuthenticatedContext doesn't store raw token;
    # let's pass it via a small helper or store it on AuthenticatedContext?
    # Even cleaner: let's add token to AuthenticatedContext in deps.py, or pass empty?
    # Wait: MCPToolExecutor needs the user's Bearer token! Let's add `token: str` to AuthenticatedContext.
    async def event_generator():
        queue: asyncio.Queue[str | None] = asyncio.Queue()

        async def _pump() -> None:
            try:
                async for event in agent.run_turn_stream(
                    user=ctx.user,
                    token=ctx.token,
                    user_message=payload.message,
                    conversation_id=payload.conversation_id,
                ):
                    await queue.put(format_sse_event(event))
            finally:
                await queue.put(None)

        task = asyncio.create_task(_pump())
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(queue.get(), timeout=5.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if chunk is None:
                    break
                yield chunk
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/start")
async def chat_start(
    payload: ChatRequest,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    agent: GenieAgent = Depends(get_genie_agent),
) -> dict[str, str]:
    """Start an async Genie turn and return a job_id for short-poll streaming."""
    _cleanup_expired_jobs()
    job_id = f"job_{secrets.token_urlsafe(12)}"
    job: dict[str, Any] = {
        "user_id": ctx.user["user_id"],
        "events": [],
        "done": False,
        "error": None,
        "created_at": time.monotonic(),
    }
    _CHAT_JOBS[job_id] = job

    async def _runner() -> None:
        try:
            async for event in agent.run_turn_stream(
                user=ctx.user,
                token=ctx.token,
                user_message=payload.message,
                conversation_id=payload.conversation_id,
            ):
                job["events"].append(event)
        except Exception as exc:
            job["error"] = str(exc)
        finally:
            job["done"] = True

    asyncio.create_task(_runner())
    return {"job_id": job_id}


@router.get("/chat/jobs/{job_id}")
async def chat_job_status(
    job_id: str,
    after: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_auth_context),
) -> dict[str, Any]:
    """Poll incremental events for an owned Genie chat job."""
    job = _CHAT_JOBS.get(job_id)
    if job is None or job["user_id"] != ctx.user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat job not found.",
        )
    events = job["events"][after:]
    return {
        "events": events,
        "next_index": after + len(events),
        "done": job["done"],
        "error": job["error"],
    }


@router.get("/conversations")
async def list_conversations(
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict[str, Any]:
    docs = await ConversationManager(db).list_conversations(ctx.user["user_id"])
    for d in docs:
        d.pop("_id", None)
    return {"items": docs}


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict[str, Any]:
    doc = await ConversationManager(db).get_conversation(
        ctx.user["user_id"], conversation_id
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    doc.pop("_id", None)
    return doc
