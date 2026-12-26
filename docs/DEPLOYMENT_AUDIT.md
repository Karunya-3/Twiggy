# Twiggy Genie — Production Deployment Audit (Stage 9, Phase 1)

Audit conducted on **2026-12-26** against the existing live deployment without modifying production environment variables or redeploying services.

---

## 1. Existing Hosting Architecture

- **Frontend Platform:** Vercel (`frontend/` Root Directory, Vite `npm run build` → `dist/`)
  - **Public URL:** `https://twiggy-theta.vercel.app`
  - **Routing & Proxy:** [vercel.json](file:///d:/Folders/twiggy/frontend/vercel.json) rewrites `/api/*` and `/health` to the Render backend and falls back all other routes to `/index.html`.
- **Backend Commerce API Platform:** Render Web Service (`backend/` Root Directory, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`)
  - **Public URL:** `https://twiggy-genie-api-r79y.onrender.com`
- **Remote MCP Server Platform:** Render Web Service (`backend/` Root Directory, `uvicorn mcp_server.server:app --host 0.0.0.0 --port $PORT`)
  - **Public URL:** `https://twiggy-genie-mcp-ch99.onrender.com/mcp` (Streamable HTTP)
- **Database Hosting:** MongoDB Atlas (`twiggy_genie` database, `AsyncMongoClient`, `10` collections + indexes; seeded with `120` restaurants, `3,000` dishes, `40` intents).
- **LLM Integration:** Google Gemini API (`google-genai`, configured via `GEMINI_MODEL=gemini-3.5-flash-lite` and `GEMINI_API_KEY`).

---

## 2. Live Health & Integration Test Results

All checks below were executed live against the deployed URLs:

| Check | Target | Observed Result | Status |
| :--- | :--- | :--- | :---: |
| Frontend loads | `GET https://twiggy-theta.vercel.app/` | `200 OK`, `<div id="root">` present | **Operational** |
| Backend health (direct) | `GET https://twiggy-genie-api-r79y.onrender.com/health` | `200 OK` (`status: "ok"`, `database: "connected"`, `environment: "production"`) | **Operational** |
| Backend health (via Vercel proxy) | `GET https://twiggy-theta.vercel.app/health` | `200 OK` (`status: "ok"`, `database: "connected"`) | **Operational** |
| Eval endpoint production gate | `POST /api/eval/token` | `403 Forbidden` (disabled in `production` as required) | **Operational** |
| User registration & cookie | `POST /api/auth/register` | `201 Created`, `Set-Cookie: twiggy_access_token` (`HttpOnly`) | **Operational** |
| Current user retrieval | `GET /api/auth/me` | `200 OK` | **Operational** |
| Dataset & restaurant search | `GET /api/restaurants?city=Bengaluru` | `200 OK`, `total: 20` | **Operational** |
| Menu & safety filtering | `GET /api/restaurants/R001/menu?veg_type=veg` | `200 OK`, `5` items, `safe_for_user` evaluated | **Operational** |
| Cart mutation | `POST /api/cart/items` | `200 OK`, `total_price: 343.0` | **Operational** |
| Order confirmation | `POST /api/cart/confirm` | `200 OK`, confirmation generated | **Operational** |
| Order placement | `POST /api/orders` | `201 Created`, `status: "PLACED"` | **Operational** |
| Order tracking & simulator | `GET /api/orders/{order_id}/track` | `200 OK`, `5` lifecycle events recorded | **Operational** |
| MCP unauthenticated gate | `POST .../mcp` (no token) | `401 Unauthorized` | **Operational** |
| **MCP authenticated `initialize` / tool discovery** | `POST https://twiggy-genie-mcp-ch99.onrender.com/mcp` | **`421 Invalid Host header`** | **Issue Found** |
| **Genie Chat tool trace** | `POST /api/agent/chat` | `200 OK` (`assistant_chunk` emitted, but `tool_call_completed` was `false` because MCP returned `421`) | **Degraded (blocked by MCP 421)** |

---

## 3. Production Configuration & Security Audit

- **CORS Allowed Origins:** Restricted to `FRONTEND_URL` (`https://twiggy-theta.vercel.app`) via `settings.cors_origins` in [config.py](file:///d:/Folders/twiggy/backend/app/core/config.py) and `CORSMiddleware` in [main.py](file:///d:/Folders/twiggy/backend/app/main.py). No `*` wildcard.
- **Cookie & HTTPS Configuration:** `_set_auth_cookie` in [auth.py](file:///d:/Folders/twiggy/backend/app/api/routes/auth.py) sets `httponly=True`, `secure=True`, `samesite="none"` in production, and Vercel's [vercel.json](file:///d:/Folders/twiggy/frontend/vercel.json) proxy provides first-party same-origin `/api/*` routing over HTTPS.
- **JWT & Revocation:** HS256 signed JWTs (`ACCESS_TOKEN_EXPIRE_MINUTES=60`), `jti` revocation stored in `revoked_tokens` with TTL index.
- **MongoDB Security:** Connection string (`MONGODB_URI`) is kept server-side only (`5s` server selection timeout, never exposed to frontend or `/health`).
- **Rate Limiting & Payload Size:** `RateLimitMiddleware` (`120` req/`60s` per IP) and `RequestSizeLimitMiddleware` (`1 MB` max) active on both FastAPI and MCP servers.
- **Gemini Key Handling:** `GEMINI_API_KEY` is read server-side only; bounded retries and daily-quota stop prevent runaway retries.
- **MCP Bearer Auth:** `MCPBearerAuthMiddleware` rejects unauthenticated requests (`401`) without logging raw tokens.
- **Error Handling & Debug Mode:** `ENVIRONMENT=production` sets logging level to `INFO` and centralized exception handlers in [exceptions.py](file:///d:/Folders/twiggy/backend/app/core/exceptions.py) prevent stack-trace leakage.

---

## 4. Configuration Issues & Deployment Limitations Identified

1. **MCP Server `421 Invalid Host header` on Render (`twiggy-genie-mcp-ch99.onrender.com`):**
   - **Cause:** `mcp` SDK's `TransportSecuritySettings` defaults to `host="127.0.0.1"`. Although [server.py](file:///d:/Folders/twiggy/backend/mcp_server/server.py#L81-L94) disables DNS-rebinding protection when `ENVIRONMENT == "production"`, the live `twiggy-genie-mcp` service on Render either has `ENVIRONMENT` not set to `production` or has not been redeployed with that commit yet.
   - **Impact:** Authenticated `/mcp` `initialize` and `list_tools` fail with `421 Invalid Host header`, which also prevents `GenieAgent` from calling MCP tools in production (`POST /api/agent/chat` falls back to `"Unable to connect to the ordering tools right now."`).
   - **Resolution (when user redeploys `twiggy-genie-mcp`):** Ensure `ENVIRONMENT=production` is set on `twiggy-genie-mcp` in Render and redeploy `twiggy-genie-mcp`.
2. **Render Free-Tier Cold Starts:** Both Render services spin down after 15 minutes of inactivity, causing ~30–50s latency on the first cold request.
3. **In-Memory Rate Limiter:** `RateLimitMiddleware` uses per-process memory, which resets on container restarts and is not shared across multiple replicas.
