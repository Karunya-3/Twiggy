# Twiggy Genie — Complete Technical Architecture & File-by-File Guide

This document provides an end-to-end technical breakdown of **Twiggy Genie**, an AI-powered food ordering platform built with **React + Vite**, **FastAPI**, **MongoDB** (PyMongo Async), the **official Python MCP SDK** (Streamable HTTP), and the **Google Gemini API** (`google-genai`).

---

## 1. End-to-End System Architecture

```mermaid
flowchart LR
    UI["React + Vite Frontend\n(localhost:5173)\nHttpOnly Cookie Auth"] -->|HTTP / SSE + Cookie| API["FastAPI Commerce Backend\n(localhost:8000)"]
    API -->|Prompt + Tool Schemas| GEM["Google Gemini API\n(google-genai)"]
    API -->|Streamable HTTP + Bearer JWT| MCP["Remote MCP Server\n(localhost:8001/mcp)"]
    MCP -->|Authenticated HTTP + Bearer JWT| API
    API -->|AsyncMongoClient| DB[("MongoDB Atlas / Community\n10 Collections + Indexes")]
```

### How a Request Flows End-to-End
1. **Browser → FastAPI (`:8000`):** The React frontend sends requests with `withCredentials: true` (Axios) or `credentials: "include"` (`fetch` SSE). Authentication uses an `HttpOnly`, `SameSite=Lax` cookie (`twiggy_access_token`) so JavaScript never touches raw JWT secrets.
2. **FastAPI → Genie Agent (`backend/agent/`):** `POST /api/agent/chat` extracts the verified user and JWT from `AuthenticatedContext` and streams Server-Sent Events (SSE).
3. **Genie Agent → Gemini & MCP (`:8001/mcp`):** Genie parses intent, checks profile constraints, discovers the 8 tools from the remote MCP server via `streamable_http_client`, and runs a bounded Gemini tool-calling loop.
4. **MCP Server → FastAPI Commerce Backend (`:8000`):** Every MCP tool delegates back to FastAPI over `httpx` with the user's Bearer token. **Zero business or safety logic is duplicated in the MCP server or LLM.**
5. **FastAPI → MongoDB:** All reads/writes go through typed repositories using PyMongo's native `AsyncMongoClient`.

---

## 2. Architectural Approaches, Rationale & Impact

| Area | Approach Used | Why It Was Chosen | Technical & Security Impact |
| :--- | :--- | :--- | :--- |
| **Auth & Session** | Argon2id password hashing + HS256 JWT + `HttpOnly` cookie (browser) & Bearer header (MCP/API) + `revoked_tokens` TTL collection | Prevents XSS token theft in browsers while supporting stateless Bearer auth for MCP Inspector & eval scripts. | Zero secrets in `localStorage`; logged-out tokens are immediately rejected until their TTL expires. |
| **Safety Enforcement** | Deterministic `safety_service.py` in FastAPI backend | LLMs can hallucinate or be tricked by prompt injections; safety rules must be 100% deterministic. | Veg/Jain/Eggetarian/Nonveg rules, budget limits, closed restaurants, and allergen checks are enforced on every cart/order mutation. |
| **Allergen Tri-State** | `known_allergens` vs `unknown` (`allergen_status`) | Dataset inspection revealed `875` dishes with `allergens: []`, including `93` whose names imply allergens (e.g., `Fish Fry`). | Empty allergen lists are **never** treated as safe; users with allergen restrictions are blocked from ordering `unknown` dishes. |
| **Prompt Injection Defense** | Untrusted data tagging (`[UNTRUSTED DATA]:`) + system prompt isolation | `8` dataset restaurants contain prompt injections in `description` (e.g., `R007`, `R023`, `R041`). | Descriptions are never concatenated into system instructions and are rendered as plain text in React (no HTML injection). |
| **Order Confirmation** | SHA-256 hashed unpredictable `confirmation_id` + atomic `find_one_and_update` + cart-mutation invalidation | Prevents replay attacks, race conditions (double ordering), and unapproved LLM order placement. | Concurrent `place_order` calls with the same confirmation ID result in exactly 1 order and `409 Conflict` for duplicates. |
| **Delivery ETA** | Haversine great-circle distance + configurable speed (`24 km/h`) & buffer (`8 min`), with city-center defaults & browser geolocation | Provides realistic ETAs without paid external maps APIs or fabricated real-time traffic claims. | Works immediately via city-center coordinates (`lat`/`lng`) or optional browser GPS, with a `20 min` fallback if coordinates are missing. |
| **MCP Integration** | Official `mcp` v2.4.0 `MCPServer` over Streamable HTTP (`/mcp`) | Standardizes tool discovery and execution for both Genie and external clients (MCP Inspector). | Enforces Bearer auth and per-user isolation on `/mcp`; no tool accepts `user_id`. |
| **Gemini Resilience** | `google-genai` SDK with `GEMINI_MODEL` env config, `30s` timeout, bounded exponential backoff, and daily-quota stop | Protects free-tier keys from quota burn and prevents infinite retry loops on hard daily limits. | Clean user-facing error messages on quota exhaustion; model can be swapped via `.env` without code edits. |

---

## 3. Complete Folder & File Inventory

### 3.1 Root Directory (`d:\Folders\twiggy\`)

| File | Purpose & Behavior |
| :--- | :--- |
| `.gitignore` | Excludes `.env`, `backend/.env`, `frontend/.env`, `.venv/`, `node_modules/`, `dist/`, and caches so secrets and build artifacts are never committed. |
| `README.md` | Quickstart guide covering architecture, prerequisites, `.env` setup, dataset import, 3-terminal startup commands, and test/build commands. |

---

### 3.2 Backend Core, Database & Entrypoint (`backend/app/`)

| File / Folder | Purpose & Behavior |
| :--- | :--- |
| `backend/requirements.txt` | Python dependencies (`fastapi`, `uvicorn`, `pydantic-settings`, `pymongo`, `argon2-cffi`, `PyJWT`, `email-validator`, `mcp`, `google-genai`, `httpx`, `pytest`, `pytest-asyncio`). |
| `backend/.env.example` | Template for required environment variables (`MONGODB_URI`, `DATABASE_NAME`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `JWT_SECRET`, URLs, `ENVIRONMENT`). |
| `backend/.env` | Local untracked environment configuration (never committed). |
| `backend/app/main.py` | FastAPI app factory (`create_app`), `lifespan` hook (connects MongoDB, ensures collections & indexes on startup, closes on shutdown), CORS restricted to `FRONTEND_URL`, security middlewares, and router mounting. |
| `backend/app/core/config.py` | Pydantic `BaseSettings` loading `.env` and defining `is_eval_enabled`, `cors_origins`, ETA constants, rate limits, and Gemini timeout/retry settings. |
| `backend/app/core/logging.py` | Configures structured console logging and suppresses noisy `pymongo` debug logs. |
| `backend/app/core/exceptions.py` | Centralized handlers for `AppError`, `HTTPException`, `RequestValidationError`, and unhandled `Exception` (prevents stack-trace or secret leakage). |
| `backend/app/core/security.py` | Argon2id password hashing/verification, HS256 JWT creation/decoding, `secrets` ID generation, and SHA-256 confirmation hashing. |
| `backend/app/core/middleware.py` | `RequestSizeLimitMiddleware` (`413` over 1 MB) and sliding-window `RateLimitMiddleware` (`429` over threshold). |
| `backend/app/core/audit.py` | Emits structured `twiggy.audit` logs for registration, login, logout, eval tokens, cart mutations, confirmations, and order events. |
| `backend/app/database/connection.py` | Manages singleton `AsyncMongoClient` lifecycle (`connect_to_mongo`, `close_mongo_connection`, `get_database`, `ping_database`). |
| `backend/app/database/collections.py` | Defines all 10 collection constants (`users`, `restaurants`, `dishes`, `carts`, `orders`, `confirmations`, `conversations`, `order_events`, `intents`, `revoked_tokens`) and `ensure_collections()`. |
| `backend/app/database/indexes.py` | Defines and idempotently creates unique, query, compound, and TTL indexes (e.g., `ttl_confirmations_expires_at`, `ttl_revoked_tokens_expires_at`). |
| `backend/app/ai/__init__.py` & `backend/app/mcp/__init__.py` | Package markers reserved for internal AI/MCP namespace alignment; active implementations live in `backend/agent/` and `backend/mcp_server/`. |

---

### 3.3 Dataset Pipeline (`backend/app/data/`)

| File | Purpose & Behavior |
| :--- | :--- |
| `backend/app/data/__init__.py` | Marks `app.data` as a runnable Python package for `python -m app.data.import_dataset`. |
| `backend/app/data/inspect_dataset.py` | Discovers extracted files, profiles fields/types, detects prompt injections (`8` restaurants), flags `spice_level: 0` (`430` dishes), checks JSON/CSV parity, and writes `docs/dataset_inspection_report.json`. |
| `backend/app/data/normalize_dataset.py` | Normalizes restaurants (adds GeoJSON `location`, flags `description_untrusted: true`), dishes (preserves numeric types, sets `allergen_status` to `"unknown"` when empty), and intents while keeping `raw_attributes`. |
| `backend/app/data/validate_dataset.py` | Compares JSON vs CSV parity, validates required fields, referential integrity, prices, ratings, diet enums, prep times, and spice ranges without silently altering ambiguous data. |
| `backend/app/data/import_dataset.py` | CLI importer (`python -m app.data.import_dataset`) performing idempotent `UpdateOne(..., upsert=True)` bulk writes to MongoDB and generating `docs/IMPORT_REPORT.md`. |

---

### 3.4 Schemas, Repositories, Services & API Routes (`backend/app/`)

| Layer | File | Purpose & Behavior |
| :--- | :--- | :--- |
| **Schemas** | `schemas/health.py` | `HealthResponse` (`status`, `database`, `environment`). |
| | `schemas/auth.py` | `RegisterRequest` (email & password strength validation, allergen alias normalization), `LoginRequest`, `ProfileUpdateRequest`, `UserProfileResponse`, `TokenResponse`, `EvalTokenRequest`, `EvalTokenResponse`. |
| | `schemas/restaurant.py` | `ETAResponse`, `RestaurantSummary`, `RestaurantListResponse`, `DishResponse`, `MenuListResponse`. |
| | `schemas/cart.py` | `CartItemAddRequest`, `CartItemUpdateRequest`, `CartItemResponse`, `CartResponse`, `ConfirmationResponse`. |
| | `schemas/order.py` | `CreateOrderRequest`, `OrderResponse`, `OrderListResponse`, `OrderEventResponse`, `OrderTrackResponse`. |
| **Repositories** | `repositories/user_repo.py` | MongoDB queries for `users` by `email` or `user_id`, plus profile updates. |
| | `repositories/token_repo.py` | Stores and checks revoked JWT `jti` entries in `revoked_tokens`. |
| | `repositories/restaurant_repo.py` | Indexed MongoDB queries for restaurant search (`city`, `cuisine`, `rating`, `is_open`, escaped `q`) and menu filtering (`veg_type`, `jain_friendly`, `spice_level`, `price`, `allergens`). |
| | `repositories/cart_repo.py` | Per-user `carts` persistence (`get_by_user_id`, `save_cart`, `clear_cart`). |
| | `repositories/confirmation_repo.py` | Stores hashed confirmations, atomically consumes valid ones (`consume_confirmation_atomic`), and invalidates unused confirmations on cart change. |
| | `repositories/order_repo.py` | Creates orders, lists user orders, performs atomic status transitions (`transition_status_atomic`), and appends/reads `order_events`. |
| **Services** | `services/auth_service.py` | Registration (with city-center coordinate defaults), login, logout (`jti` revocation), profile updates, and isolated `eval_<id>` user creation. |
| | `services/eta_service.py` | Haversine distance (`haversine_km`), `CITY_CENTER_COORDINATES`, `resolve_city_coordinates()`, and `calculate_delivery_eta()`. |
| | `services/safety_service.py` | Deterministic enforcement of diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens (`known_allergens` vs `unknown`), availability, price, and budget. |
| | `services/restaurant_service.py` | Orchestrates restaurant search, menu retrieval, dish details, ETA resolution, and per-user safety annotations. |
| | `services/cart_service.py` | Multi-item / multi-restaurant cart mutations with live DB price/safety revalidation and confirmation invalidation on every change. |
| | `services/confirmation_service.py` | Revalidates cart & budget, generates unpredictable `cfm_...` IDs, stores SHA-256 hash, and consumes atomically. |
| | `services/order_service.py` | Places orders from consumed confirmations, clears cart, lists/retrieves/tracks orders, and enforces cancellable status rules (`PLACED`/`ACCEPTED` only). |
| | `services/order_simulator.py` | Idempotent lifecycle state machine (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`) persisting `order_events`. |
| | `services/simulator_worker.py` | Schedules non-blocking `asyncio` background simulation tasks when an order is created. |
| **API & Deps** | `api/deps.py` | `get_auth_context` (reads Bearer header or `HttpOnly` cookie, verifies JWT & revocation), `get_current_user`, `get_optional_user`, and service factories. |
| | `api/routes/__init__.py` | Aggregates and mounts all route modules onto `api_router`. |
| | `api/routes/health.py` | `GET /health` verifying API and MongoDB ping (`200` / `503`). |
| | `api/routes/auth.py` | `/api/auth/register`, `/login`, `/logout`, `/me` (sets/clears `HttpOnly` cookie). |
| | `api/routes/eval.py` | `POST /api/eval/token` (gated by `is_eval_enabled`). |
| | `api/routes/restaurants.py` | `/api/restaurants`, `/api/restaurants/{id}`, `/api/restaurants/{id}/menu`, `/api/dishes/{id}`. |
| | `api/routes/cart.py` | `/api/cart`, `/api/cart/items`, `/api/cart/items/{dish_id}`, `/api/cart/confirm`. |
| | `api/routes/orders.py` | `/api/orders`, `/api/orders/{id}`, `/api/orders/{id}/cancel`, `/api/orders/{id}/track`. |
| | `api/routes/agent.py` | `POST /api/agent/chat` (SSE streaming) and `/api/agent/conversations` history endpoints. |

---

### 3.5 Remote MCP Server (`backend/mcp_server/`)

| File | Purpose & Behavior |
| :--- | :--- |
| `mcp_server/__init__.py` | Package marker. |
| `mcp_server/server.py` | Configures `MCPServer`, exposes Streamable HTTP at `/mcp`, and attaches `MCPBearerAuthMiddleware`, `RequestSizeLimitMiddleware`, `RateLimitMiddleware`, and CORS. |
| `mcp_server/auth.py` | Extracts Bearer token (never logging it), verifies JWT, calls `GET /api/auth/me`, and builds `AuthenticatedUserContext`. |
| `mcp_server/context.py` | `AuthenticatedUserContext` dataclass and `ContextVar` binding the verified user per request. |
| `mcp_server/backend_client.py` | Async `httpx` client (`BackendClient`) forwarding Bearer tokens to `BACKEND_URL`. |
| `mcp_server/schemas.py` | Typed Pydantic output models for MCP tools and `wrap_untrusted_text()` for restaurant descriptions. |
| `mcp_server/tools/__init__.py` | Package marker for isolated tool modules. |
| `mcp_server/tools/restaurant_tools.py` | Tool 1: `search_restaurants`. |
| `mcp_server/tools/menu_tools.py` | Tool 2: `get_menu`. |
| `mcp_server/tools/cart_tools.py` | Tools 3 & 4: `add_to_cart`, `view_cart`. |
| `mcp_server/tools/order_tools.py` | Tools 5, 6, 7 & 8: `preview_order`, `place_order`, `track_order`, `cancel_order`. |

---

### 3.6 Genie AI Agent (`backend/agent/`)

| File | Purpose & Behavior |
| :--- | :--- |
| `agent/__init__.py` | Package marker. |
| `agent/gemini_client.py` | `GeminiClient` wrapping `google-genai` with `GEMINI_MODEL`, timeout, bounded exponential backoff, daily-quota detection (`GeminiQuotaExhaustedError`), and latency/token logging. |
| `agent/prompts.py` | Builds system instructions containing the authoritative user profile, confirmation rules, and `[UNTRUSTED DATA]:` defense rules. |
| `agent/intent_parser.py` | Deterministic NLU pre-parser extracting diet, allergens, cuisine, spice, budget, ETA, quantity, ambiguous references, and explicit vs vague order approvals. |
| `agent/conversation_manager.py` | Persists per-user conversations in MongoDB, redacts sensitive keys (`sanitize_for_storage`), and compacts messages exceeding `CONVERSATION_MAX_MESSAGES` into `summary`. |
| `agent/tool_executor.py` | `MCPToolExecutor` bridging Gemini `FunctionDeclaration` schemas to the remote `/mcp` Streamable HTTP server. |
| `agent/response_formatter.py` | Produces sanitized SSE event frames (`assistant_chunk`, `tool_call_started`, `tool_call_completed`, `tool_call_failed`, `clarification_required`, `cart_updated`, `order_preview_created`, `order_placed`). |
| `agent/agent.py` | `GenieAgent` orchestrator coordinating clarification checks, bounded Gemini tool loops, hard `place_order` confirmation guardrails, and conversation persistence. |

---

### 3.7 Backend Test Suite (`backend/tests/`)

| File | Coverage |
| :--- | :--- |
| `tests/__init__.py` | Package marker. |
| `tests/test_health.py` | CORS origin restriction, all 10 collections & index specs, `/health` `200` and `503` responses. |
| `tests/test_data_pipeline.py` | Real dataset validation (`120`/`3,000`/`40`), untrusted description preservation, unknown allergen marking, integrity error detection, bulk upsert idempotency, and import report rendering. |
| `tests/test_commerce_api.py` | Unauthorized `401` blocks, register/login/logout token revocation, eval token isolation & production gate, ETA calculation, diet/allergen/closed-restaurant/negative-price/quantity rejections, multi-item cart, confirmation invalidation/expiry/replay, cross-user order isolation, delivered cancellation block, and simulator idempotency. |
| `tests/test_mcp_server.py` | Streamable HTTP `/mcp` auth rejection, `/api/eval/token` compatibility, discovery of all 8 tools (verifying no `user_id` arg), full order flow, confirmation reuse block, and cross-user isolation. |
| `tests/test_genie_agent.py` | Intent parsing & profile precedence, secret redaction, conversation compaction & ownership, daily quota stop, confirmation guardrail, and `/api/agent/chat` SSE streaming. |
| `tests/test_preference_memory.py` | Unique `user_preferences` index, `DELIVERED`-only extraction, idempotency, and `GET /api/auth/me/preferences`. |
| `tests/test_bonus_features.py` | Hinglish NLU parsing, shared-link group orders (friend add + host checkout), and time/weather suggestions. |

---

### 3.8 React + Vite Frontend (`frontend/`)

| File | Purpose & Behavior |
| :--- | :--- |
| `frontend/package.json` & `package-lock.json` | React 18, Vite 6, `react-router-dom`, `axios`, `lucide-react`. |
| `frontend/vite.config.js` | Configures React plugin and dev server on port `5173`. |
| `frontend/.env.example` & `frontend/.env` | Sets `VITE_API_BASE_URL=http://localhost:8000`. |
| `frontend/index.html` | Root HTML shell mounting `#root`. |
| `frontend/src/main.jsx` | React entry point rendering `<App />` and `index.css`. |
| `frontend/src/index.css` | Warm neutral & white design system (`#faf8f5`, `#ffffff`, `#f97316` coral/orange accent), responsive sidebar, chat, and mobile cart drawer styles. |
| `frontend/src/App.jsx` | React Router setup wrapped in `ErrorBoundary` and `AuthProvider`, managing protected routes and sidebar conversation state. |
| `frontend/src/context/AuthContext.jsx` | Session state via `GET /api/auth/me`, `login`, `register`, `logout`, `updateProfile`, and `ProtectedRoute`. |
| `frontend/src/services/api.js` | Axios client (`withCredentials: true`) and `fetch` SSE streaming client (`credentials: "include"`), with zero tokens stored in `localStorage`. |
| `frontend/src/components/ErrorBoundary.jsx` | Catches unexpected React render errors with a reload recovery button. |
| `frontend/src/components/Loading.jsx` | Reusable spinner status indicator. |
| `frontend/src/components/Layout.jsx` | Dashboard sidebar (logo, New Chat, Recent Conversations, navigation, Logout) and mobile topbar. |
| `frontend/src/components/ChatWindow.jsx` | Welcome card, suggested prompts, message list, auto-scroll, and error display. |
| `frontend/src/components/ChatMessage.jsx` | Renders user/assistant bubbles, safe bold formatting (`**...**`), clarification badges, `ToolCallTrace`, and `OrderPreviewCard`. |
| `frontend/src/components/ChatInput.jsx` | Controlled chat input bar and Send button. |
| `frontend/src/components/ToolCallTrace.jsx` | Displays live MCP tool execution status, readable activity labels, and timestamps. |
| `frontend/src/components/CartPanel.jsx` | Persistent desktop cart panel / mobile drawer with quantity controls, totals, ETA, and Preview Order trigger. |
| `frontend/src/components/OrderPreviewCard.jsx` | Displays itemized preview, total, address, ETA, expiry, and explicit Approve / Cancel actions. |
| `frontend/src/components/RestaurantCard.jsx` | Displays restaurant name, cuisine, rating, ETA, open/closed badge, and plain-text description. |
| `frontend/src/components/DishCard.jsx` | Displays dish price, diet/Jain badges, spice level, prep time, allergen warnings (explicitly flagging `unknown` allergen status), and Add to Cart button. |
| `frontend/src/pages/LoginPage.jsx` | Email/password login form. |
| `frontend/src/pages/RegisterPage.jsx` | Account registration + dietary/allergen/budget setup + browser geolocation button. |
| `frontend/src/pages/ProfilePage.jsx` | Profile & safety preference editor + browser geolocation button. |
| `frontend/src/pages/GenieDashboardPage.jsx` | Main workspace combining `ChatWindow` (SSE streaming) and `CartPanel`. |
| `frontend/src/pages/RestaurantsPage.jsx` | Restaurant search/filter view and interactive menu view. |
| `frontend/src/pages/OrdersPage.jsx` | Order history, 5-step progress tracker, `order_events` timeline with 3s polling, and order cancellation. |
| `frontend/src/pages/HomePage.jsx` | Initial Stage 1 health-check landing page (retained for reference). |

---

### 3.9 Dataset & Documentation (`dataset/` & `docs/`)

| File | Purpose & Behavior |
| :--- | :--- |
| `dataset/original/1797832421911-twiggy_genie_v1.zip` | Original unmodified dataset archive. |
| `dataset/extracted/twiggy_genie_v1/*` | Extracted `README.md`, `restaurants.json`/`.csv` (`120` records), `dishes.json`/`.csv` (`3,000` records), and `intents.json` (`40` intents). |
| `docs/DATASET_ANALYSIS.md` | Stage 0 schema inventory, data quality findings, prompt injection examples, and MongoDB design. |
| `docs/dataset_inspection_report.json` | Machine-readable output from `inspect_dataset.py`. |
| `docs/IMPORT_REPORT.md` | Live MongoDB Atlas import report (`120` restaurants, `3,000` dishes, `40` intents). |
| `docs/MCP_SERVER.md` | Guide for running the MCP server and connecting via MCP Inspector. |
| `docs/DEPLOYMENT_AUDIT.md` | Live Stage 9 audit of Vercel, Render API, Render MCP, and MongoDB Atlas. |
| `docs/PROJECT_ARCHITECTURE_AND_FILE_GUIDE.md` | This complete architecture and file-by-file technical reference. |
