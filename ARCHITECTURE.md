# Twiggy + Genie — Architecture

## System Overview

Twiggy + Genie is a full-stack AI food-ordering application with deterministic backend commerce guardrails, an authenticated Remote MCP Server (Streamable HTTP), and a Google Gemini-powered conversational assistant.

```mermaid
flowchart LR
    User["User Browser"] -->|"HTTPS / Vite Dev Proxy"| FE["React + Vite + TypeScript (frontend/)"]
    FE -->|"REST (/api/auth, /api/profile, /api/cart, /api/orders)"| API["FastAPI App (backend/main.py)"]
    FE -->|"SSE Stream (POST /api/agent/chat)"| Agent["Genie Agent Service (backend/services/agent_service.py)"]
    Agent -->|"google-genai SDK (Stream + Tool Calls)"| Gemini["Google Gemini API (gemini-3.5-flash-lite)"]
    Agent -->|"Official MCP Client (Streamable HTTP + User Bearer Token)"| MCP["Remote MCP Server (/mcp, backend/mcp_server.py)"]
    API --> Services["Domain Services (cart, order, restaurant, guardrails)"]
    MCP --> Services
    Services -->|"SQLAlchemy 2.0 + psycopg (SSL)"| DB["Supabase PostgreSQL"]
```

---

## Component Architecture

### 1. React + Vite Frontend (`frontend/`)
- **Entry & State:** [App.tsx](file:///c:/Projects/twiggy-genie/frontend/src/App.tsx) manages authentication state strictly in React memory (never persisted in `localStorage`).
- **API & SSE Client:** [api.ts](file:///c:/Projects/twiggy-genie/frontend/src/api.ts) reads `VITE_API_BASE` for production deployments and falls back to relative paths in local development via the Vite proxy in [vite.config.ts](file:///c:/Projects/twiggy-genie/frontend/vite.config.ts).
- **Screens & Panels:**
  - `AuthPanel` — Signup (with diet, allergens, city, address, budget), Login, and Logout.
  - `ProfileModal` — View/update profile, dietary preferences, allergens, address, coordinates, and budget.
  - `ChatPanel` — Progressive SSE streaming assistant responses, live MCP tool execution cards (`tool_start` / `tool_result`), error banners, and Clear Chat.
  - `CartPanel` — Live backend cart sync, quantity controls, item removal, clear cart, and order tracking/advancement/cancellation.
  - `OrderPreviewModal` — Displays items, total, ETA, budget check, delivery address, and explicit high-value (> ₹2,000) confirmation checkbox.

### 2. FastAPI Backend (`backend/main.py`)
- Built via `create_app()` with `CORSMiddleware` configured from `CORS_ORIGINS` (defaulting to local Vite origins).
- Exposes REST routers under `/api/auth`, `/api/eval/token`, `/api/profile`, `/api/restaurants`, `/api/cart`, `/api/orders`, `/api/agent`, and `/health`.
- Mounts the FastMCP Streamable HTTP Starlette app at `/` so `/mcp` is served directly alongside REST endpoints, sharing FastAPI's `lifespan` for `StreamableHTTPSessionManager`.

### 3. Supabase PostgreSQL & SQLAlchemy Data Layer (`backend/database.py`, `backend/models.py`)
- Connects to Supabase PostgreSQL using SQLAlchemy 2.0 and `psycopg` with `sslmode=require` enforced for remote hosts and `prepare_threshold=None` for Supabase pooler compatibility.
- **12 tables:**
  - Catalog: `restaurants` (`R001`–`R120`, parsed `open_time`/`close_time`/`is_overnight`), `dishes` (`D0001`–`D3000`, `spice_level` 0–5, INR integer `price`, duplicate dish names allowed), `allergens` (7 declared codes), `dish_allergens`.
  - Auth & Users: `users`, `user_profiles` (`diet`, `allergens[]`, `city`, address/coords, `budget`), `auth_tokens` (SHA-256 `token_hash`).
  - Commerce: `carts` (one active cart per user via partial unique index), `cart_items`, `orders` (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` / `CANCELLED`), `order_items` (immutable snapshots), `order_confirmations` (single-use SHA-256 tokens with TTL and `cart_fingerprint`).

### 4. Authentication Flow (`backend/auth.py`, `backend/api/auth.py`)
- Passwords hashed with salted `hashlib.scrypt` and verified with `hmac.compare_digest`.
- Bearer tokens generated with `secrets.token_urlsafe(32)`; only SHA-256 hashes are stored in `auth_tokens`.
- `POST /api/eval/token` creates an isolated evaluation user + profile per call and returns a unique Bearer token.
- Every protected REST endpoint and `/mcp` request resolves the user from the Bearer token; cross-user cart/order access is blocked.

### 5. Official MCP Server (`backend/mcp_server.py`)
- Implemented with `mcp.server.fastmcp.FastMCP` over **Streamable HTTP** at `/mcp`.
- Uses `TwiggyTokenVerifier` (`TokenVerifier`) + MCP SDK `BearerAuthBackend` / `AuthContextMiddleware` / `RequireAuthMiddleware` so unauthenticated requests receive `401 Unauthorized`.
- `TransportSecuritySettings` enables DNS rebinding protection using `MCP_ALLOWED_HOSTS`, and `AuthSettings` reads `MCP_PUBLIC_BASE_URL` / `MCP_SERVER_URL`.
- Exposes **8 typed tools** reusing backend services: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

### 6. Gemini Agent Orchestration (`backend/services/agent_service.py`)
- Uses Google's official `google-genai` SDK (`GEMINI_API_KEY` kept strictly on the backend, default model `gemini-3.5-flash-lite`).
- Connects per request to `/mcp` using `streamable_http_client` + `ClientSession` (in-process ASGI when called from FastAPI, or `MCP_SERVER_URL`), forwarding the user's Bearer token.
- Discovers tools via `list_tools()`, executes calls via `call_tool()`, streams SSE frames (`token`, `tool_start`, `tool_result`, `error`, `done` with `usage`), applies bounded retries on transient `429`/`500`/`503`/`504`/transport errors, and guarantees a final tool-less text synthesis if `MAX_TOOL_ROUNDS` is reached.

### 7. Cart, Order Confirmation & Guardrails (`backend/services/`)
- **Diet & Allergen Guardrails (`guardrails.py`):** Enforced in backend services on cart add, cart update, order preview, and order placement (`veg`, `eggetarian`, `jain`, `nonveg`; 7 declared allergens via `dish_allergens`).
- **Availability Guardrails:** Enforces `is_open=true` and `Asia/Kolkata` `open_hours` (including overnight `18:00-02:00` windows). Untrusted `restaurant.description` fields (including prompt injections) are never used for security, availability, or address decisions.
- **Order Confirmation Security (`order_service.py`):** `preview_order` generates a 15-minute single-use `confirmation_id` bound to `user_id` and `cart_fingerprint`. Cart edits invalidate pending confirmations. `place_order` locks the confirmation row (`FOR UPDATE`), requires `additional_confirmation=true` above ₹2,000, and atomically converts the cart.

### 8. Evaluation Architecture (`backend/evaluation/run_evaluation.py`)
- Evaluates the 40 intents in `twiggy_genie_v1/intents.json` end-to-end (`POST /api/eval/token` → `POST /api/agent/chat` → `/mcp` → Supabase), verifying actual cart/order DB state, guardrail violations, prompt-injection resistance, tool counts, latency, TTFT, and Gemini `usage_metadata` token/cost estimates, then cleans up only evaluation-created users.
