"""Bearer-token authentication for the Twiggy Genie MCP server."""

from __future__ import annotations

import logging
import jwt

from app.core.security import decode_access_token
from mcp_server.backend_client import BackendAPIError, BackendClient, get_backend_client
from mcp_server.context import AuthenticatedUserContext

logger = logging.getLogger("twiggy.mcp.auth")


class MCPAuthError(Exception):
    """Raised when Bearer authentication fails."""


def extract_bearer_token(authorization_header: str | None) -> str:
    """Extract Bearer token from Authorization header without logging the token."""
    if not authorization_header:
        raise MCPAuthError("Missing Authorization header.")
    parts = authorization_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise MCPAuthError("Invalid Authorization header format; expected Bearer token.")
    return parts[1].strip()


async def authenticate_request(
    authorization_header: str | None,
    backend_client: BackendClient | None = None,
) -> AuthenticatedUserContext:
    """Verify JWT signature/expiration, fetch user from backend, and build context."""
    token = extract_bearer_token(authorization_header)
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError as exc:
        logger.warning("Rejected invalid or expired MCP bearer token")
        raise MCPAuthError("Invalid or expired bearer token.") from exc

    client = backend_client or get_backend_client()
    try:
        user = await client.request("GET", "/api/auth/me", token=token)
    except BackendAPIError as exc:
        logger.warning("Backend rejected MCP bearer token (status=%s)", exc.status_code)
        raise MCPAuthError(exc.detail) from exc

    if str(user.get("user_id")) != str(payload.get("sub")):
        raise MCPAuthError("Token subject mismatch.")

    return AuthenticatedUserContext(
        user_id=str(user["user_id"]),
        token=token,
        name=str(user["name"]),
        email=str(user["email"]),
        city=str(user["city"]),
        address=str(user.get("address", "")),
        diet=str(user["diet"]),
        allergens=list(user.get("allergens", [])),
        default_budget=user.get("default_budget"),
        lat=user.get("lat"),
        lng=user.get("lng"),
    )
