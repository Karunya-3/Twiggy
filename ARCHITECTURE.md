# Twiggy Genie — System Architecture

## 1. Architecture Diagram

```mermaid
flowchart LR
    Browser["React + Vite SPA\n(Vercel: twiggy-theta.vercel.app)\nHttpOnly Cookie Auth"]
    Proxy["Vercel Edge Rewrites\n(/api/* & /health)"]
    API["FastAPI Commerce Backend\n(Render: twiggy-genie-api-r79y.onrender.com)\nAuth, Safety, ETA, Cart, Orders, SSE"]
    Agent["Genie AI Agent\n(backend/agent/)\nIntent Parser, Guardrails, History"]
    Gemini["Google Gemini API\n(gemini-3.5-flash-lite)"]
    MCP["Remote MCP Server\n(Render: twiggy-genie-mcp-ch99.onrender.com/mcp)\nStreamable HTTP + Bearer JWT"]
    Weather["Open-Meteo API\n(Free, Keyless Weather)"]
    DB[("MongoDB Atlas\n(twiggy_genie)\n12 Collections + Indexes")]

    Browser -->|Same-Origin HTTPS| Proxy
    Proxy -->|Proxied HTTPS| API
    API --> Agent
    API -->|Time & Weather Suggestions| Weather
    Agent -->|google-genai| Gemini
    Agent -->|Streamable HTTP + Bearer JWT| MCP
    MCP -->|Authenticated HTTP + Bearer JWT| API
    API -->|PyMongo AsyncMongoClient| DB
```

---

## 2. MongoDB Data Model (`twiggy_genie`)

1. **`users`** — `user_id` (unique), `name`, `email` (unique), `password_hash` (Argon2id), `address`, `city`, `lat`, `lng`, `diet` (`veg` | `jain` | `eggetarian` | `nonveg`), `allergens` (`list[str]`), `default_budget`, `is_eval`, `created_at`.
2. **`restaurants`** — `id` (`R001`–`R120`, unique), `name`, `city` (indexed), `cuisine` (indexed), `lat`, `lng`, `location` (GeoJSON `Point`), `rating` (indexed), `open_hours`, `is_open` (indexed), `price_band`, `description` (`description_untrusted: true`, `description_has_injection_signal`).
3. **`dishes`** — `id` (`D0001`–`D3000`, unique), `restaurant_id` (indexed), `name`, `veg_type` (indexed), `jain_friendly` (indexed), `spice_level`, `allergens` (`list[str]`), `allergen_status` (`known_allergens` | `unknown`), `price` (indexed), `prep_minutes`, `rating` (indexed).
4. **`carts`** — `user_id` (unique), `restaurant_id`, `restaurant_ids`, `items` (`[{dish_id, restaurant_id, dish_name, unit_price, quantity, subtotal}]`), `total_price`, `updated_at`.
5. **`confirmations`** — `confirmation_id` (SHA-256 hash, unique), `confirmation_hash`, `user_id`, `restaurant_id`, `restaurant_ids`, `cart_snapshot`, `total_price`, `created_at`, `expires_at` (TTL index `expireAfterSeconds=0`), `used`.
6. **`orders`** — `order_id` (unique), `user_id` (indexed), `restaurant_id`, `items`, `total_price`, `status` (`PLACED` | `ACCEPTED` | `PREPARING` | `OUT_FOR_DELIVERY` | `DELIVERED` | `CANCELLED`), `delivery_address`, `created_at` (indexed), `updated_at`.
7. **`order_events`** — `order_id` (indexed), `status`, `message`, `created_at` (indexed).
8. **`conversations`** — `conversation_id`, `user_id` (indexed), `summary`, `messages` (sanitized, capped at `CONVERSATION_MAX_MESSAGES`), `context` (`last_restaurants`, `last_dishes`, `last_cart_items`, `active_confirmation_id`, `last_order_id`), `updated_at`.
9. **`intents`** — `id` (`1`–`40`, unique), `profile`, `text`, `expect` (preserved verbatim from dataset).
10. **`revoked_tokens`** — `jti` (unique), `user_id`, `expires_at` (TTL index `expireAfterSeconds=0`).
11. **`user_preferences`** — `user_id` (unique), `frequently_ordered_dishes`, `favourite_restaurants`, `cuisine_preferences`, `spice_preferences`, `typical_order_budget`, `preferred_order_times`, `frequently_ordered_combinations`, `total_completed_orders`, `processed_order_ids`, `last_updated`. Updated **only** when an order reaches `DELIVERED`.
12. **`group_orders`** — `group_id` (unique), `share_token` (unique), `host_user_id`, `host_name`, `title`, `status` (`OPEN` | `CHECKED_OUT`), `items` (`[{participant_name, dish_id, restaurant_id, dish_name, unit_price, quantity, subtotal}]`), `total_price`, `created_at`, `updated_at`.

---

## 3. Key Engineering Trade-offs

| Decision | Chosen Approach | Alternative Considered | Trade-off & Rationale |
| :--- | :--- | :--- | :--- |
| **Browser Auth** | `HttpOnly` cookie (`twiggy_access_token`) + Vercel `/api/*` same-origin proxy | Storing JWT in `localStorage` + `Authorization` header | Prevents XSS token theft and avoids Chrome third-party cookie blocking between `.vercel.app` and `.onrender.com`, at the cost of a `vercel.json` rewrite rule. |
| **Safety Enforcement** | Deterministic `safety_service.py` in FastAPI backend | Relying on LLM system prompts alone | Guarantees zero diet/allergen/budget bypasses even under prompt injection, at the cost of strict backend validation errors when the LLM proposes an unsafe item. |
| **Allergen Handling** | Tri-state (`known_allergens` vs `unknown`); block `unknown` for allergic users | Treating `allergens: []` as safe | Prevents false-safe recommendations on the `875` dataset dishes with empty allergen lists (including `93` dishes whose names imply allergens like `Fish Fry`). |
| **MCP Architecture** | Separate Streamable HTTP server (`/mcp`) delegating to FastAPI via HTTP | Direct DB queries inside MCP tools | Zero duplicated business logic and full compatibility with MCP Inspector, at the cost of one extra internal HTTP hop. |
| **Delivery ETA** | Haversine distance (`24 km/h` + `8 min` buffer) with city-center defaults & optional browser GPS | Paid Google Maps / Distance Matrix API | Zero external API cost and deterministic behavior without fabricating real-time traffic, trading road-network precision for straight-line + buffer estimates. |
| **Order Simulation** | Async background state machine with atomic `find_one_and_update` + 3s frontend polling | External webhook / WebSocket server | Simple, reliable across free-tier PaaS hosts with no extra broker, trading instant push for 3s polling latency. |
| **Voice & Weather** | Built-in browser Web Speech API (`SpeechRecognition` / `speechSynthesis`) + Open-Meteo | Paid speech-to-text / paid weather APIs | Zero API cost and no extra secrets; degrades gracefully if browser mic or Open-Meteo is unavailable. |
| **Preference Memory** | Derived strictly from `DELIVERED` orders with `processed_order_ids` idempotency | Learning from cart adds or cancelled orders | Prevents abandoned/cancelled choices from polluting recommendations; host safety rules always override preferences. |
