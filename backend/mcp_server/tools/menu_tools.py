"""Menu inspection MCP tool."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from mcp_server.auth import authenticate_request
from mcp_server.backend_client import BackendAPIError, get_backend_client
from mcp_server.context import AuthenticatedUserContext, get_current_user_context
from mcp_server.schemas import GetMenuOutput, MenuDishItem


async def _resolve_user(ctx: Context | None) -> AuthenticatedUserContext:
    try:
        return get_current_user_context()
    except PermissionError:
        auth_header = ctx.headers.get("authorization") if ctx and ctx.headers else None
        return await authenticate_request(auth_header)


def register_menu_tools(mcp: MCPServer) -> None:
    """Register menu retrieval tools on the MCP server."""

    @mcp.tool(
        name="get_menu",
        description=(
            "Fetch a restaurant's menu with optional price, dietary, and spice filters. "
            "Returns structured dish details including allergens, allergen_status "
            "('known_allergens' or 'unknown'), and per-user safety evaluation. "
            "Never assume 'unknown' allergen status is safe."
        ),
    )
    async def get_menu(
        restaurant_id: Annotated[
            str,
            Field(..., min_length=1, max_length=64, description="Restaurant ID (e.g., R001)."),
        ],
        max_price: Annotated[
            float | None,
            Field(default=None, ge=0, le=100000, description="Maximum dish price in INR."),
        ] = None,
        veg_type: Annotated[
            str | None,
            Field(
                default=None,
                pattern="^(veg|egg|nonveg)$",
                description="Filter by veg_type: veg, egg, or nonveg.",
            ),
        ] = None,
        jain_friendly: Annotated[
            bool | None,
            Field(default=None, description="Filter to Jain-friendly dishes only when true."),
        ] = None,
        max_spice: Annotated[
            int | None,
            Field(default=None, ge=0, le=5, description="Maximum spice level (0 to 5)."),
        ] = None,
        available_only: Annotated[
            bool | None,
            Field(default=None, description="When true, return only dishes from open restaurants."),
        ] = None,
        limit: Annotated[
            int,
            Field(default=25, ge=1, le=100, description="Maximum number of dishes to return."),
        ] = 25,
        ctx: Context | None = None,
    ) -> GetMenuOutput | dict[str, Any]:
        user = await _resolve_user(ctx)
        client = get_backend_client()
        try:
            data = await client.request(
                "GET",
                f"/api/restaurants/{restaurant_id}/menu",
                token=user.token,
                params={
                    "max_price": max_price,
                    "veg_type": veg_type,
                    "jain_friendly": jain_friendly,
                    "max_spice": max_spice,
                    "available_only": available_only,
                    "limit": limit,
                },
            )
        except BackendAPIError as exc:
            return {"error": exc.detail, "status_code": exc.status_code}

        rest = data["restaurant"]
        dishes = [
            MenuDishItem(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                veg_type=d["veg_type"],
                jain_friendly=bool(d["jain_friendly"]),
                spice_level=int(d["spice_level"]),
                allergens=list(d.get("allergens", [])),
                allergen_status=d["allergen_status"],
                price=float(d["price"]),
                prep_minutes=int(d["prep_minutes"]),
                rating=float(d["rating"]),
                availability=bool(d.get("availability", True)),
                safe_for_user=d.get("safe_for_user"),
                safety_reasons=list(d.get("safety_reasons", [])),
            )
            for d in data.get("items", [])
        ]
        return GetMenuOutput(
            restaurant_id=rest["id"],
            restaurant_name=rest["name"],
            is_open=bool(rest["is_open"]),
            dishes=dishes,
            total=int(data.get("total", len(dishes))),
        )
