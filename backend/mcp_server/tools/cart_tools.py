"""Shopping cart MCP tools (add_to_cart, view_cart)."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from mcp_server.auth import authenticate_request
from mcp_server.backend_client import BackendAPIError, get_backend_client
from mcp_server.context import AuthenticatedUserContext, get_current_user_context
from mcp_server.schemas import CartItemOut, CartViewOutput

DEFAULT_DELIVERY_FEE = 0.0


async def _resolve_user(ctx: Context | None) -> AuthenticatedUserContext:
    try:
        return get_current_user_context()
    except PermissionError:
        auth_header = ctx.headers.get("authorization") if ctx and ctx.headers else None
        return await authenticate_request(auth_header)


async def _build_cart_view(
    user: AuthenticatedUserContext, cart_data: dict[str, Any]
) -> CartViewOutput:
    client = get_backend_client()
    items = [CartItemOut(**i) for i in cart_data.get("items", [])]
    subtotal = float(cart_data.get("total_price", 0.0))
    eta_minutes: int | None = None

    rest_id = cart_data.get("restaurant_id")
    if rest_id:
        try:
            rest = await client.request(
                "GET", f"/api/restaurants/{rest_id}", token=user.token
            )
            eta_minutes = (rest.get("estimated_eta") or {}).get("eta_minutes")
        except BackendAPIError:
            eta_minutes = None

    return CartViewOutput(
        user_id=cart_data["user_id"],
        restaurant_id=rest_id,
        items=items,
        subtotal=subtotal,
        delivery_fee=DEFAULT_DELIVERY_FEE,
        total=round(subtotal + DEFAULT_DELIVERY_FEE, 2),
        estimated_eta_minutes=eta_minutes,
    )


def register_cart_tools(mcp: MCPServer) -> None:
    """Register cart management tools on the MCP server."""

    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add a dish to the authenticated user's cart. The backend deterministically "
            "validates restaurant availability, dish availability, user diet, Jain "
            "restrictions, allergens (blocking unknown allergens), price, and single-restaurant "
            "cart consistency. Never supply or override prices."
        ),
    )
    async def add_to_cart(
        dish_id: Annotated[
            str,
            Field(..., min_length=1, max_length=64, description="Dish ID (e.g., D0001)."),
        ],
        quantity: Annotated[
            int,
            Field(..., ge=1, le=50, description="Quantity to add (1 to 50)."),
        ],
        ctx: Context | None = None,
    ) -> CartViewOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        try:
            cart_data = await client.request(
                "POST",
                "/api/cart/items",
                token=user.token,
                json_body={"dish_id": dish_id, "quantity": quantity},
            )
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        return await _build_cart_view(user, cart_data)

    @mcp.tool(
        name="view_cart",
        description=(
            "View the authenticated user's current shopping cart, including items, "
            "quantities, unit prices, subtotals, delivery fee, total, and estimated ETA."
        ),
    )
    async def view_cart(ctx: Context | None = None) -> CartViewOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        try:
            cart_data = await client.request("GET", "/api/cart", token=user.token)
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        return await _build_cart_view(user, cart_data)
