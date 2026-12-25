# Twiggy + Genie — Remote MCP Server (Stage 4)

## Architecture

The Remote MCP Server is built with the official **Python MCP SDK** (`mcp.server.fastmcp.FastMCP`) and mounted directly into the FastAPI application ([backend/main.py](file:///c:/Projects/twiggy-genie/backend/main.py)) using **Streamable HTTP** transport.

- **MCP Server Module:** [backend/mcp_server.py](file:///c:/Projects/twiggy-genie/backend/mcp_server.py)
- **FastAPI Mount & Lifespan:** [backend/main.py](file:///c:/Projects/twiggy-genie/backend/main.py) runs `mcp_server.session_manager.run()` inside FastAPI's `lifespan` context and mounts `mcp_server.streamable_http_app()` at `/` so the MCP endpoint is served at **`/mcp`**.
- **Shared Domain Services:** All 8 MCP tools reuse the existing Stage 3 services (`restaurant_service.py`, `cart_service.py`, `order_service.py`, `guardrails.py`) and PostgreSQL models without duplicating business logic or bypassing guardrails.

---

## Endpoint & Transport

- **Endpoint:** `/mcp` (e.g., `http://127.0.0.1:8000/mcp`)
- **Transport:** MCP **Streamable HTTP** (`GET` / `POST` / `DELETE` on `/mcp` with `Mcp-Session-Id` session management).
- **DNS Rebinding Protection:** Enabled via `TransportSecuritySettings` allowing `127.0.0.1:*`, `localhost:*`, `[::1]:*`, and `testserver`.

---

## Authentication & User Isolation

Every request to `/mcp` is authenticated via the official MCP SDK middleware (`BearerAuthBackend` + `AuthContextMiddleware` + `RequireAuthMiddleware`) backed by `TwiggyTokenVerifier`:

1. Clients must send `Authorization: Bearer <token>` (obtained from `POST /api/auth/signup`, `POST /api/auth/login`, or `POST /api/eval/token`).
2. `TwiggyTokenVerifier.verify_token` hashes the incoming token (`SHA-256`) and validates it against `auth_tokens` in Supabase PostgreSQL (checking existence, `revoked_at`, `expires_at`, and `user.is_active`).
3. Missing, invalid, or expired tokens are rejected with **HTTP `401 Unauthorized`** before any MCP tool runs.
4. Tools resolve the authenticated `User` solely from `mcp.server.auth.middleware.auth_context.get_access_token()` — never from tool arguments or a shared global user.

---

## Tools Reference (8 Tools)

### 1. `search_restaurants`
Search currently open restaurants in a city (respecting `is_open` and `Asia/Kolkata` `open_hours`).
- **Inputs:**
  - `city` (`string`, required)
  - `cuisine` (`string | null`, optional)
  - `diet` (`"veg" | "nonveg" | "jain" | "eggetarian" | null`, optional — defaults to user profile diet)
  - `allergens` (`list[string] | null`, optional — defaults to user profile allergens)
  - `minimum_rating` (`float | null`, `1.0–5.0`, optional)
  - `maximum_price` (`int | null`, `> 0`, optional)
  - `maximum_eta` (`int | null`, `> 0`, optional)
- **Output:** `{ city, count, restaurants: [{ id, name, city, cuisine, rating, price_band, open_hours, is_open, matching_dish_count, min_dish_price, estimated_min_eta_minutes, description }] }`.

### 2. `get_menu`
Retrieve restaurant details and all dishes for a restaurant.
- **Inputs:** `restaurant_id` (`string`, required, e.g. `"R001"`)
- **Output:** `{ restaurant: { id, name, city, cuisine, rating, open_hours, is_open, is_currently_open_ist, price_band, description }, dishes: [{ dish_id, name, price, veg_type, jain_friendly, allergens, spice_level, rating, prep_minutes }] }`.

### 3. `add_to_cart`
Add a dish to the authenticated user's active cart (enforces diet, allergen, restaurant availability, and single-restaurant cart rules).
- **Inputs:** `dish_id` (`string`, required), `quantity` (`int`, `1–100`, required)
- **Output:** `{ cart_id, restaurant_id, restaurant_name, items, total_items, total_amount }`.

### 4. `view_cart`
View the authenticated user's active cart and subtotal.
- **Inputs:** None
- **Output:** `{ cart_id, restaurant_id, restaurant_name, items, total_items, total_amount }`.

### 5. `preview_order`
Validate cart, guardrails, and budget; generate a single-use `confirmation_id`. Never places an order.
- **Inputs:** None
- **Output:** `{ confirmation_id, restaurant_id, restaurant_name, items, total_amount, estimated_delivery_minutes, expires_at, requires_additional_confirmation, budget, within_budget, message }`.

### 6. `place_order`
Place an order atomically using a valid, unexpired, user-owned `confirmation_id`. Orders exceeding INR 2,000 require `additional_confirmation=true`.
- **Inputs:** `confirmation_id` (`string`, required), `additional_confirmation` (`boolean`, default `false`)
- **Output:** `{ order_id, restaurant_id, restaurant_name, status, total_amount, delivery_address, estimated_eta_minutes, items, created_at }`.

### 7. `track_order`
Track status and ETA for an order owned by the authenticated user.
- **Inputs:** `order_id` (`string` UUID, required)
- **Output:** `{ order_id, restaurant_id, restaurant_name, status, estimated_eta_minutes, delivery_address, total_amount, updated_at }`.

### 8. `cancel_order`
Cancel an eligible (`PLACED` or `ACCEPTED`) order owned by the authenticated user.
- **Inputs:** `order_id` (`string` UUID, required)
- **Output:** `{ order_id, restaurant_id, restaurant_name, status, total_amount, updated_at }`.

---

## Running Locally

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

- Health check: `GET http://127.0.0.1:8000/health`
- Eval token: `POST http://127.0.0.1:8000/api/eval/token`
- MCP endpoint: `http://127.0.0.1:8000/mcp` (requires `Authorization: Bearer <token>`)

---

## Connecting with the Official Python MCP Client

```python
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

headers = {"Authorization": "Bearer <your-token>"}
async with httpx.AsyncClient(headers=headers) as http_client:
    async with streamable_http_client(
        "http://127.0.0.1:8000/mcp", http_client=http_client
    ) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("search_restaurants", {"city": "Bengaluru"})
```
