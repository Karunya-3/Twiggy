# Twiggy Genie — Remote MCP Server Guide

The Twiggy Genie MCP server exposes 8 authenticated tools over **Streamable HTTP** at `/mcp` using the official Python MCP SDK (`mcp`).

## 1. Architecture

- **Endpoint:** `http://localhost:8001/mcp`
- **Transport:** Streamable HTTP (`MCPServer.streamable_http_app`)
- **Backend Delegation:** Every tool delegates to the FastAPI commerce backend (`BACKEND_URL`, default `http://localhost:8000`) using the caller's verified Bearer token. No commerce business logic is duplicated in the MCP server.

## 2. Running the Servers

Start the FastAPI commerce backend (`localhost:8000`):

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```

Start the MCP server (`localhost:8001`):

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe mcp_server.server:app --host 0.0.0.0 --port 8001
```

## 3. Obtaining an Evaluation Token

When evaluation mode is enabled (default in non-production), issue a fresh isolated user token:

```powershell
curl -X POST http://localhost:8000/api/eval/token `
  -H "Content-Type: application/json" `
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}'
```

Use the returned `token` as `Authorization: Bearer <token>` against `http://localhost:8001/mcp`.

## 4. Connecting with MCP Inspector

1. Launch MCP Inspector:
   ```powershell
   npx @modelcontextprotocol/inspector
   ```
2. Select **Streamable HTTP** transport.
3. Set URL to `http://localhost:8001/mcp`.
4. Add Custom Header:
   - **Name:** `Authorization`
   - **Value:** `Bearer <your-token>`
5. Click **Connect**, then inspect **Tools** (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) and test the `add_to_cart` -> `preview_order` -> `place_order` flow.

## 5. Available Tools

| Tool | Purpose |
| :--- | :--- |
| `search_restaurants` | Search restaurants by city, cuisine, rating, ETA, and optional dish filters |
| `get_menu` | Retrieve restaurant menu with diet, price, spice, and allergen (`known_allergens` vs `unknown`) details |
| `add_to_cart` | Add dish to authenticated user's cart with full backend safety/price validation |
| `view_cart` | View items, subtotals, delivery fee, total, and estimated ETA |
| `preview_order` | Validate cart and generate single-use `confirmation_id` without placing an order |
| `place_order` | Atomically consume `confirmation_id` and place order |
| `track_order` | Retrieve order status and `order_events` for owned orders |
| `cancel_order` | Cancel eligible (`PLACED`/`ACCEPTED`) owned orders |
