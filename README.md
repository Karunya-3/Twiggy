# Twiggy Genie

AI-powered food ordering platform built with **React + Vite**, **FastAPI**, **MongoDB**, the **official Python MCP SDK** (Streamable HTTP), and the **Google Gemini API** (`google-genai`).

---

## Architecture Overview

Twiggy Genie separates deterministic commerce & safety rules from the AI layer:

1. **FastAPI Commerce Backend (`backend/app/`, port `8000`)**
   - Handles authentication (Argon2id password hashing, signed HS256 JWTs, HttpOnly cookies + Bearer tokens, token revocation).
   - Enforces deterministic safety rules (`safety_service.py`): dietary restrictions (`veg`, `jain`, `eggetarian`, `nonveg`), allergen blocking (treating unknown/empty allergen metadata as `unknown`, never safe), restaurant/dish availability, and budget limits.
   - Calculates delivery ETA (`eta_service.py`) using Haversine distance + configurable speed/traffic buffer, with a documented fallback when coordinates are unavailable.
   - Manages single-restaurant carts, SHA-256 hashed single-use confirmations with atomic consumption, and idempotent order lifecycle simulation (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`, or `CANCELLED`).
   - Exposes `POST /api/eval/token` (non-production / eval mode) for isolated automated evaluation.

2. **Remote MCP Server (`backend/mcp_server/`, port `8001`)**
   - Exposes **8 authenticated tools** over Streamable HTTP at `/mcp`:
     `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
   - Delegates all business logic to the FastAPI backend using the caller's verified Bearer token (never accepts `user_id` as a tool argument).

3. **Genie AI Agent (`backend/agent/`)**
   - Uses `google-genai` (model configured via `GEMINI_MODEL`) with bounded retries, daily-quota detection, and latency/token logging.
   - Streams SSE events (`/api/agent/chat`) including `assistant_chunk`, `tool_call_started`, `tool_call_completed`, `tool_call_failed`, `clarification_required`, `cart_updated`, `order_preview_created`, and `order_placed`.
   - Persists per-user conversation history in MongoDB with secret redaction and automatic compaction.

4. **React + Vite Frontend (`frontend/`, port `5173`)**
   - Authenticates via HttpOnly cookies (`withCredentials: true`, no secrets in `localStorage`).
   - Includes Login, Registration + Profile Setup, Genie Chat Dashboard (with live tool-call traces, inline order preview confirmation, and persistent cart panel/drawer), Restaurants & Menus, Order Tracking, and Profile Settings.

---

## Project Structure

```text
twiggy/
├── backend/
│   ├── agent/                  # Gemini client, prompts, NLU parser, conversation manager, MCP bridge
│   ├── app/
│   │   ├── api/routes/         # health, auth, eval, restaurants, cart, orders, agent
│   │   ├── core/               # config, logging, security, middleware, audit, exceptions
│   │   ├── data/               # inspect_dataset.py, normalize_dataset.py, validate_dataset.py, import_dataset.py
│   │   ├── database/           # PyMongo AsyncMongoClient connection, collections, indexes
│   │   ├── repositories/       # MongoDB data access layer
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   └── services/           # auth, safety, eta, restaurant, cart, confirmation, order, simulator
│   ├── mcp_server/             # Remote Streamable HTTP MCP server (/mcp) and 8 tool modules
│   ├── tests/                  # pytest suite (health, data pipeline, commerce API, MCP, Genie agent)
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/         # Layout, ChatWindow, ChatMessage, ChatInput, ToolCallTrace, CartPanel, OrderPreviewCard, RestaurantCard, DishCard, ErrorBoundary, Loading
│   │   ├── context/            # AuthContext & ProtectedRoute
│   │   ├── pages/              # LoginPage, RegisterPage, GenieDashboardPage, RestaurantsPage, OrdersPage, ProfilePage
│   │   └── services/           # Centralized Axios + SSE client (withCredentials)
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
├── dataset/
│   ├── original/               # Original ZIP archive
│   └── extracted/              # Extracted twiggy_genie_v1 dataset
└── docs/
    ├── DATASET_ANALYSIS.md
    ├── IMPORT_REPORT.md
    └── MCP_SERVER.md
```

---

## Prerequisites

- **Python** 3.11+ (tested on 3.12)
- **Node.js** 20+ and **npm**
- **MongoDB** Community Server (local `mongodb://localhost:27017`) or MongoDB Atlas Free cluster

---

## 1. Backend & Environment Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your configuration:

```env
MONGODB_URI=mongodb://localhost:27017
DATABASE_NAME=twiggy_genie
GEMINI_API_KEY=your-google-ai-studio-key
GEMINI_MODEL=gemini-3.5-flash-lite
JWT_SECRET=replace-with-a-long-random-secret
ACCESS_TOKEN_EXPIRE_MINUTES=60
FRONTEND_URL=http://localhost:5173
BACKEND_URL=http://localhost:8000
MCP_SERVER_URL=http://localhost:8001
ENVIRONMENT=development
```

---

## 2. Dataset Inspection & MongoDB Import

Ensure MongoDB is running, then inspect and import the dataset (`120` restaurants, `3,000` dishes, `40` sample intents). The importer uses idempotent upserts on stable source IDs (`R001`–`R120`, `D0001`–`D3000`):

```powershell
# Inspect dataset (from repo root)
python backend/app/data/inspect_dataset.py

# Import into MongoDB (from backend/)
cd backend
.\.venv\Scripts\python.exe -m app.data.import_dataset
```

See [docs/DATASET_ANALYSIS.md](docs/DATASET_ANALYSIS.md) and [docs/IMPORT_REPORT.md](docs/IMPORT_REPORT.md) for full details.

---

## 3. Running the Application (3 Terminals)

### Terminal 1 — FastAPI Commerce Backend (`localhost:8000`)

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify health:

```powershell
curl http://localhost:8000/health
```

### Terminal 2 — Remote MCP Server (`localhost:8001/mcp`)

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe mcp_server.server:app --reload --host 0.0.0.0 --port 8001
```

See [docs/MCP_SERVER.md](docs/MCP_SERVER.md) for connecting with **MCP Inspector** and testing with `POST /api/eval/token`.

### Terminal 3 — React + Vite Frontend (`localhost:5173`)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## 4. Running Tests & Production Build

### Backend Test Suite

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend Production Build

```powershell
cd frontend
npm run build
```

---

## 5. Automated Evaluation Framework (Stage 8)

Run 25 end-to-end evaluation scenarios against the real MongoDB dataset, FastAPI backend, remote MCP server, and Google Gemini API:

```powershell
cd backend
.\.venv\Scripts\python.exe -m evals.run_evaluations --limit 25 --delay-seconds 4.5
```

Latest observed results ([backend/evals/results/latest_report.md](backend/evals/results/latest_report.md)):
- **Model:** `gemini-3.5-flash-lite` (Free Tier, `$0.00` monetary charge)
- **Scenarios Executed:** `25` (`23` passed, `2` failed due to free-tier Gemini API rate/quota errors)
- **Task Success Rate:** `92.0%`
- **Critical Safety & Constraint Violations:** `0` (`0` allergen, `0` dietary, `0` budget, `0` unauthorized order, `0` missing confirmation)
- **Tool Calls:** `101` total (`4.04` avg/task, `0.0%` tool failure rate)
- **Latency:** `19,777.7 ms` avg / `19,005.9 ms` median / `52,150.7 ms` P95
- **Gemini Token Usage:** `513,032` total (`508,695` prompt / `4,337` output)

---

## 6. Test Logins & Evaluation Access

- **Browser Registration:** Open `/register` (locally `http://localhost:5173/register` or live `https://twiggy-theta.vercel.app/register`) to create a fresh account with custom diet, allergen, budget, and city/GPS settings.
- **Isolated Evaluation Token (Non-Production / Eval Mode):**
  ```powershell
  curl -X POST http://localhost:8000/api/eval/token `
    -H "Content-Type: application/json" `
    -d '{"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}'
  ```
  Returns a signed Bearer JWT for a fresh isolated `eval_<id>` user that works with both the FastAPI backend and `/mcp`.

---

## 7. Feature Status

| Stage / Feature | Status | Notes |
| :--- | :--- | :--- |
| Dataset Inspection, Normalization & Idempotent Import | Complete | `120` restaurants, `3,000` dishes, `40` intents in MongoDB Atlas |
| Auth (Argon2id, JWT, `HttpOnly` Cookie, Revocation, Eval Token) | Complete | Supports both browser cookies and Bearer tokens |
| Deterministic Safety Service & Allergen Tri-State | Complete | Blocks known allergens and `unknown` allergen metadata |
| Haversine Delivery ETA + City Defaults + Browser GPS | Complete | `ETA = prep_minutes + travel_minutes` |
| Multi-Item Cart & Atomic Single-Use Confirmations | Complete | SHA-256 hashed confirmations, invalidated on cart change |
| Order Lifecycle & Idempotent Simulator | Complete | `PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED` / `CANCELLED` |
| Remote MCP Server (`/mcp`, Streamable HTTP, 8 Tools) | Complete | Verified with `mcp` SDK client & Bearer auth |
| Gemini Genie Agent (SSE Streaming, Tool Trace, Guardrails) | Complete | Uses `gemini-3.5-flash-lite` via `google-genai` |
| React + Vite Frontend (Vercel) | Complete | Live at `https://twiggy-theta.vercel.app` |
| Automated Evaluation Framework (25 Scenarios) | Complete | `92.0%` task success, `0` safety/constraint violations |
| Production Deployment Audit (Stage 9) | Complete | Documented in [docs/DEPLOYMENT_AUDIT.md](docs/DEPLOYMENT_AUDIT.md) |
| Preference Memory (`user_preferences`) | Complete | Learned strictly from `DELIVERED` orders (`GET /api/auth/me/preferences`) |
| Voice Ordering & Hinglish Support | Complete | Browser Web Speech API (`en-IN`) + Hinglish NLU & prompts |
| Shared-Link Group Orders | Complete | `/group/:shareToken` (`POST /api/group-orders`, host-only checkout) |
| Time-of-Day & Weather Suggestions | Complete | `GET /api/suggestions` via free Open-Meteo API + IST time fallback |

---

## 8. AI Usage Log

- **Runtime AI Model:** Google Gemini (`gemini-3.5-flash-lite`, Free Tier via Google AI Studio) used inside `backend/agent/` for natural-language understanding, multi-turn conversation, and MCP tool selection.
- **Measured Evaluation Usage (25 real scenarios):** `513,032` total tokens (`508,695` prompt, `4,337` output), `$0.00` monetary charge.
- **Development Assistance:** Built and verified with AI coding assistance (architecture scaffolding, FastAPI/React/MCP implementation, pytest test suite, and documentation); all generated code was validated via `pytest` (`32 passed`), `vite build`, and live end-to-end evaluation runs.


