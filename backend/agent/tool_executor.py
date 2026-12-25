"""MCP tool discovery and execution bridge for Genie."""

from __future__ import annotations

import json
from typing import Any, Callable

import httpx
from google.genai import types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import get_settings


def _clean_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert MCP JSON Schema into a Gemini-compatible parameter schema."""
    cleaned = dict(schema)
    cleaned.pop("title", None)
    cleaned.pop("$defs", None)
    cleaned.pop("default", None)
    if "anyOf" in cleaned:
        non_null = [s for s in cleaned["anyOf"] if s.get("type") != "null"]
        if non_null:
            base = _clean_json_schema(non_null[0])
            if "description" in cleaned and "description" not in base:
                base["description"] = cleaned["description"]
            return base
    if "properties" in cleaned and isinstance(cleaned["properties"], dict):
        cleaned["properties"] = {
            k: _clean_json_schema(v) for k, v in cleaned["properties"].items()
        }
    return cleaned


class MCPToolExecutor:
    """Executes MCP tools over Streamable HTTP using the caller's Bearer token."""

    def __init__(
        self,
        *,
        mcp_url: str | None = None,
        http_client_factory: Callable[[str], httpx.AsyncClient] | None = None,
    ) -> None:
        settings = get_settings()
        base = (mcp_url or settings.MCP_SERVER_URL).rstrip("/")
        self.mcp_endpoint = base if base.endswith("/mcp") else f"{base}/mcp"
        self.http_client_factory = http_client_factory

    def _build_http_client(self, token: str) -> httpx.AsyncClient:
        if self.http_client_factory is not None:
            return self.http_client_factory(token)
        return httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=20.0,
        )

    async def list_gemini_tools(self, token: str) -> list[types.Tool]:
        """Discover MCP tools and convert them to Gemini FunctionDeclarations."""
        http_client = self._build_http_client(token)
        async with http_client:
            async with streamable_http_client(
                self.mcp_endpoint, http_client=http_client
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools_resp = await session.list_tools()

        declarations: list[types.FunctionDeclaration] = []
        for t in tools_resp.tools:
            params = _clean_json_schema(t.input_schema or {"type": "object", "properties": {}})
            declarations.append(
                types.FunctionDeclaration(
                    name=t.name,
                    description=t.description or "",
                    parameters=params,
                )
            )
        return [types.Tool(function_declarations=declarations)]

    async def call_tool(
        self,
        *,
        token: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        """Invoke a single MCP tool over Streamable HTTP and return parsed JSON."""
        safe_args = {k: v for k, v in arguments.items() if k != "user_id"}
        http_client = self._build_http_client(token)
        async with http_client:
            async with streamable_http_client(
                self.mcp_endpoint, http_client=http_client
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    res = await session.call_tool(tool_name, safe_args)

        if res.structured_content is not None:
            data = res.structured_content
            if isinstance(data, dict) and "result" in data and len(data) == 1:
                data = data["result"]
            return data if isinstance(data, dict) else {"result": data}

        if res.content:
            text = getattr(res.content[0], "text", "")
            try:
                parsed = json.loads(text)
                return parsed if isinstance(parsed, dict) else {"result": parsed}
            except Exception:
                return {"result": text}
        return {}
