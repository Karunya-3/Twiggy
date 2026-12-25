"""Authenticated user context for MCP tool execution."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AuthenticatedUserContext:
    """Verified user context derived strictly from a validated Bearer JWT."""

    user_id: str
    token: str
    name: str
    email: str
    city: str
    address: str
    diet: str
    allergens: list[str] = field(default_factory=list)
    default_budget: float | None = None
    lat: float | None = None
    lng: float | None = None


_current_user_ctx: ContextVar[AuthenticatedUserContext | None] = ContextVar(
    "mcp_current_user_ctx", default=None
)


def set_current_user_context(ctx: AuthenticatedUserContext | None):
    return _current_user_ctx.set(ctx)


def reset_current_user_context(token) -> None:
    _current_user_ctx.reset(token)


def get_current_user_context() -> AuthenticatedUserContext:
    ctx = _current_user_ctx.get()
    if ctx is None:
        raise PermissionError("Authentication required: missing verified user context.")
    return ctx
