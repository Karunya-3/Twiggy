"""Order preview, placement, tracking, and cancellation MCP tools."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from mcp_server.auth import authenticate_request
from mcp_server.backend_client import BackendAPIError, get_backend_client
from mcp_server.context import AuthenticatedUserContext, get_current_user_context
from mcp_server.schemas import (
    CartItemOut,
    OrderOutput,
    OrderPreviewOutput,
    OrderTrackOutput,
)


async def _resolve_user(ctx: Context | None) -> AuthenticatedUserContext:
    try:
        return get_current_user_context()
    except PermissionError:
        auth_header = ctx.headers.get("authorization") if ctx and ctx.headers else None
        return await authenticate_request(auth_header)


def register_order_tools(mcp: MCPServer) -> None:
    """Register order preview, placement, tracking, and cancellation tools."""

    @mcp.tool(
        name="preview_order",
        description=(
            "Validate the authenticated user's cart against safety, availability, and "
            "budget rules and generate a single-use confirmation_id for checkout. "
            "Does NOT place the order. Always ask the user to confirm before calling place_order."
        ),
    )
    async def preview_order(
        ctx: Context | None = None,
    ) -> OrderPreviewOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        try:
            cfm = await client.request("POST", "/api/cart/confirm", token=user.token)
            rest = await client.request(
                "GET", f"/api/restaurants/{cfm['restaurant_id']}", token=user.token
            )
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        eta_minutes = (rest.get("estimated_eta") or {}).get("eta_minutes")
        address = user.address.strip() or user.city
        return OrderPreviewOutput(
            confirmation_id=cfm["confirmation_id"],
            restaurant_id=cfm["restaurant_id"],
            items=[CartItemOut(**i) for i in cfm.get("items", [])],
            total_amount=float(cfm["total_price"]),
            delivery_address=address,
            estimated_eta_minutes=eta_minutes,
            expires_at=str(cfm["expires_at"]),
        )

    @mcp.tool(
        name="place_order",
        description=(
            "Place an order using a valid, unexpired, single-use confirmation_id "
            "returned by preview_order. Only call after the user explicitly confirms."
        ),
    )
    async def place_order(
        confirmation_id: Annotated[
            str,
            Field(..., min_length=8, max_length=256, description="Confirmation ID from preview_order."),
        ],
        delivery_address: Annotated[
            str | None,
            Field(default=None, max_length=300, description="Optional delivery address override."),
        ] = None,
        ctx: Context | None = None,
    ) -> OrderOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        body: dict[str, Any] = {"confirmation_id": confirmation_id}
        if delivery_address:
            body["delivery_address"] = delivery_address
        try:
            order = await client.request(
                "POST", "/api/orders", token=user.token, json_body=body
            )
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        return OrderOutput(
            order_id=order["order_id"],
            restaurant_id=order["restaurant_id"],
            items=[CartItemOut(**i) for i in order.get("items", [])],
            total_price=float(order["total_price"]),
            status=order["status"],
            delivery_address=order["delivery_address"],
            created_at=str(order["created_at"]),
            updated_at=str(order["updated_at"]),
        )

    @mcp.tool(
        name="track_order",
        description=(
            "Track an existing order belonging to the authenticated user, returning its "
            "current status and chronological order_events."
        ),
    )
    async def track_order(
        order_id: Annotated[
            str,
            Field(..., min_length=1, max_length=128, description="Order ID to track."),
        ],
        ctx: Context | None = None,
    ) -> OrderTrackOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        try:
            data = await client.request(
                "GET", f"/api/orders/{order_id}/track", token=user.token
            )
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        o = data["order"]
        return OrderTrackOutput(
            order=OrderOutput(
                order_id=o["order_id"],
                restaurant_id=o["restaurant_id"],
                items=[CartItemOut(**i) for i in o.get("items", [])],
                total_price=float(o["total_price"]),
                status=o["status"],
                delivery_address=o["delivery_address"],
                created_at=str(o["created_at"]),
                updated_at=str(o["updated_at"]),
            ),
            events=list(data.get("events", [])),
        )

    @mcp.tool(
        name="cancel_order",
        description=(
            "Cancel an eligible order (PLACED or ACCEPTED) belonging to the authenticated "
            "user. Delivered or already-cancelled orders cannot be cancelled."
        ),
    )
    async def cancel_order(
        order_id: Annotated[
            str,
            Field(..., min_length=1, max_length=128, description="Order ID to cancel."),
        ],
        ctx: Context | None = None,
    ) -> OrderOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        try:
            order = await client.request(
                "POST", f"/api/orders/{order_id}/cancel", token=user.token
            )
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        return OrderOutput(
            order_id=order["order_id"],
            restaurant_id=order["restaurant_id"],
            items=[CartItemOut(**i) for i in order.get("items", [])],
            total_price=float(order["total_price"]),
            status=order["status"],
            delivery_address=order["delivery_address"],
            created_at=str(order["created_at"]),
            updated_at=str(order["updated_at"]),
        )
