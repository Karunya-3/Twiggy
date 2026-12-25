"""End-to-end tests for the Twiggy Genie remote MCP server over Streamable HTTP."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.api.deps import get_db
from app.main import create_app
from mcp_server.backend_client import BackendClient, set_backend_client
from mcp_server.server import create_mcp_app
from tests.test_commerce_api import InMemoryDB


def _extract_tool_json(result) -> dict:
    assert result.is_error is False, f"Tool returned error: {result.content}"
    if result.structured_content is not None:
        data = result.structured_content
        if isinstance(data, dict) and "result" in data and len(data) == 1:
            return data["result"]
        return data
    return json.loads(result.content[0].text)


@pytest.fixture
def mcp_test_apps():
    db = InMemoryDB()
    commerce_app = create_app()
    commerce_app.dependency_overrides[get_db] = lambda: db

    # Point MCP's BackendClient directly at the in-process FastAPI commerce app
    set_backend_client(
        BackendClient(
            base_url="http://commerce.local",
            transport=httpx.ASGITransport(app=commerce_app),
        )
    )
    mcp_app = create_mcp_app()
    return commerce_app, mcp_app, db


@pytest.mark.asyncio
async def test_mcp_rejects_unauthenticated_and_invalid_tokens(mcp_test_apps) -> None:
    _commerce_app, mcp_app, _db = mcp_test_apps
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app),
        base_url="http://127.0.0.1:8001",
    ) as client:
        no_auth = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert no_auth.status_code == 401

        bad_auth = await client.post(
            "/mcp",
            headers={"Authorization": "Bearer invalid.jwt.token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert bad_auth.status_code == 401


@pytest.mark.asyncio
async def test_mcp_eval_token_discovery_and_full_order_flow(mcp_test_apps) -> None:
    commerce_app, mcp_app, _db = mcp_test_apps

    with (
        patch("app.main.connect_to_mongo", new=AsyncMock()),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
        patch("app.api.routes.orders.schedule_order_simulation"),
    ):
        # 1. Obtain isolated eval token from FastAPI backend
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=commerce_app),
            base_url="http://commerce.local",
        ) as api_client:
            eval_resp = await api_client.post(
                "/api/eval/token",
                json={
                    "diet": "veg",
                    "allergens": ["peanuts"],
                    "city": "Bengaluru",
                    "budget": 500,
                },
            )
            assert eval_resp.status_code == 200
            token_user1 = eval_resp.json()["token"]

            eval_resp2 = await api_client.post(
                "/api/eval/token",
                json={
                    "diet": "veg",
                    "allergens": [],
                    "city": "Bengaluru",
                    "budget": 500,
                },
            )
            token_user2 = eval_resp2.json()["token"]

        # 2. Connect to /mcp over Streamable HTTP using the eval token
        async with mcp_app.router.lifespan_context(mcp_app):
            http_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mcp_app),
                base_url="http://127.0.0.1:8001",
                headers={"Authorization": f"Bearer {token_user1}"},
            )
            async with http_client:
                async with streamable_http_client(
                    "http://127.0.0.1:8001/mcp", http_client=http_client
                ) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()

                        # Tool discovery: verify all 8 tools and no user_id argument
                        tools_resp = await session.list_tools()
                        tool_names = {t.name for t in tools_resp.tools}
                        assert tool_names == {
                            "search_restaurants",
                            "get_menu",
                            "add_to_cart",
                            "view_cart",
                            "preview_order",
                            "place_order",
                            "track_order",
                            "cancel_order",
                        }
                        for t in tools_resp.tools:
                            props = (t.input_schema or {}).get("properties", {})
                            assert "user_id" not in props

                        # Tool 1: search_restaurants
                        search_res = _extract_tool_json(
                            await session.call_tool("search_restaurants", {"city": "Bengaluru"})
                        )
                        assert search_res["total"] >= 1
                        assert search_res["restaurants"][0]["description_untrusted"].startswith(
                            "[UNTRUSTED DATA]:"
                        )

                        # Tool 2: get_menu
                        menu_res = _extract_tool_json(
                            await session.call_tool("get_menu", {"restaurant_id": "R001"})
                        )
                        assert menu_res["restaurant_id"] == "R001"
                        allergen_statuses = {d["id"]: d["allergen_status"] for d in menu_res["dishes"]}
                        assert allergen_statuses["D0001"] == "known_allergens"
                        assert allergen_statuses["D0004"] == "unknown"

                        # Tool 3: add_to_cart (allergen violation D0003 blocked, unknown D0004 blocked)
                        bad_add = _extract_tool_json(
                            await session.call_tool(
                                "add_to_cart", {"dish_id": "D0003", "quantity": 1}
                            )
                        )
                        assert "error" in bad_add

                        unknown_add = _extract_tool_json(
                            await session.call_tool(
                                "add_to_cart", {"dish_id": "D0004", "quantity": 1}
                            )
                        )
                        assert "error" in unknown_add

                        # Valid add_to_cart (D0001)
                        ok_add = _extract_tool_json(
                            await session.call_tool(
                                "add_to_cart", {"dish_id": "D0001", "quantity": 2}
                            )
                        )
                        assert ok_add["total"] == 300.0

                        # Tool 4: view_cart
                        cart_res = _extract_tool_json(await session.call_tool("view_cart", {}))
                        assert len(cart_res["items"]) == 1
                        assert cart_res["estimated_eta_minutes"] is not None

                        # Tool 5: preview_order
                        preview_res = _extract_tool_json(
                            await session.call_tool("preview_order", {})
                        )
                        cfm_id = preview_res["confirmation_id"]
                        assert cfm_id.startswith("cfm_")

                        # Tool 6: place_order (succeeds once, fails on reuse)
                        order_res = _extract_tool_json(
                            await session.call_tool("place_order", {"confirmation_id": cfm_id})
                        )
                        order_id = order_res["order_id"]
                        assert order_res["status"] == "PLACED"

                        reuse_res = _extract_tool_json(
                            await session.call_tool("place_order", {"confirmation_id": cfm_id})
                        )
                        assert "error" in reuse_res

                        # Tool 7: track_order
                        track_res = _extract_tool_json(
                            await session.call_tool("track_order", {"order_id": order_id})
                        )
                        assert track_res["order"]["order_id"] == order_id
                        assert len(track_res["events"]) == 1

                        # Tool 8: cancel_order
                        cancel_res = _extract_tool_json(
                            await session.call_tool("cancel_order", {"order_id": order_id})
                        )
                        assert cancel_res["status"] == "CANCELLED"

            # 3. Verify User 2 cannot track User 1's order
            http_client2 = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mcp_app),
                base_url="http://127.0.0.1:8001",
                headers={"Authorization": f"Bearer {token_user2}"},
            )
            async with http_client2:
                async with streamable_http_client(
                    "http://127.0.0.1:8001/mcp", http_client=http_client2
                ) as (read_stream2, write_stream2):
                    async with ClientSession(read_stream2, write_stream2) as session2:
                        await session2.initialize()
                        cross_track = _extract_tool_json(
                            await session2.call_tool("track_order", {"order_id": order_id})
                        )
                        assert "error" in cross_track
                        assert cross_track["status_code"] == 404
