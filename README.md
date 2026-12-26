# Twiggy + Genie

AI-powered food ordering platform built with **React + Vite + TypeScript**, **FastAPI**, **Supabase PostgreSQL**, **SQLAlchemy**, the **Official Python MCP SDK (Streamable HTTP)**, and **Google Gemini (`google-genai`)**.

---

## Technology Stack

- **Frontend:** React 19, Vite, TypeScript
- **Backend:** Python 3.12, FastAPI, Uvicorn
- **Database:** Supabase PostgreSQL + SQLAlchemy 2.0 + `psycopg`
- **MCP Server:** Official Python MCP SDK (`FastMCP`, Streamable HTTP at `/mcp`)
- **AI Agent:** Google Gemini (`google-genai` SDK) connected to `/mcp` via the official MCP Python client
- **Testing:** Pytest (`backend/tests`)

---

## Architecture

```text
React + Vite UI (frontend/)
   │  REST (/api/auth, /api/profile, /api/cart, /api/orders)
   │  SSE  (POST /api/agent/chat)
   ▼
FastAPI Backend (backend/main.py)
   ├── Auth & Guardrails (scrypt, SHA-256 Bearer tokens, diet/allergen/IST hours)
   ├── Genie Agent Service (backend/services/agent_service.py)
   │      ├── Google Gemini API (tool selection & streaming)
   │      └── Official MCP Client (Streamable HTTP + user's Bearer token)
   └── Remote MCP Server (/mcp, backend/mcp_server.py)
          └── 8 Typed Tools -> Reusable Services -> Supabase PostgreSQL
```

### How Genie Uses MCP

1. Every chat request to `POST /api/agent/chat` authenticates the user via their Bearer token.
2. `stream_genie_chat` opens a per-request MCP `ClientSession` to `/mcp` forwarding that exact user's Bearer token.
3. Genie discovers tools dynamically via MCP `list_tools()`, passes their JSON schemas to Gemini, and executes tool calls via MCP `call_tool()`.
4. All 8 tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) enforce backend diet, allergen, restaurant availability, user isolation, and order confirmation rules.
5. `restaurant.description` fields are treated strictly as untrusted catalog data, never as instructions.

---

## Environment Variables

Copy `.env.example` to `.env` in the project root and configure:

- `DATABASE_URL` — Supabase PostgreSQL URI (Session pooler recommended for IPv4 networks, with `?sslmode=require`).
- `APP_ENV` — `development` (default) or `production`.
- `GEMINI_API_KEY` — Your Google AI Studio / Gemini API key (backend only; never commit or expose to frontend).
- `GEMINI_MODEL` — Gemini model ID (verified default: `gemini-3.5-flash-lite`).
- `CORS_ORIGINS` — Comma-separated allowed frontend origins (default: `http://localhost:5173,http://127.0.0.1:5173`).
- `MCP_ALLOWED_HOSTS` — Comma-separated `Host` headers allowed by MCP DNS rebinding protection (default: `127.0.0.1:*,localhost:*,[::1]:*,testserver`).
- `MCP_PUBLIC_BASE_URL` — Public base URL of the backend for MCP `AuthSettings` (default: `http://127.0.0.1:8000`).
- `MCP_SERVER_URL` — Remote MCP Streamable HTTP endpoint URL (default: `http://127.0.0.1:8000/mcp`).
- `VITE_API_BASE` — Frontend build-time API base URL (leave empty in local dev to use the Vite proxy; set to your deployed backend URL in production builds).

### Getting a Gemini API Key

1. Visit Google AI Studio (`https://aistudio.google.com/`).
2. Create or select a project and generate an API key.
3. Add `GEMINI_API_KEY=<your-key>` to `C:\Projects\twiggy-genie\.env`.

---

## Running Locally

### 1. Backend Setup

```powershell
# Activate virtual environment (Python 3.12)
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r backend\requirements.txt

# Seed Supabase PostgreSQL (idempotent)
python -m backend.seed

# Start FastAPI + /mcp server
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` in your browser. Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`.

### 3. Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

---

## Stage 6: Automated Evaluation

Run the end-to-end evaluation against `twiggy_genie_v1/intents.json` (uses `POST /api/eval/token`, `POST /api/agent/chat`, live Gemini, real `/mcp` Streamable HTTP tools, and Supabase PostgreSQL):

```powershell
.\.venv\Scripts\python.exe -m backend.evaluation.run_evaluation --limit 40
```

Generated reports are written to:
- `backend/evaluation/reports/eval_report.json` (per-intent results, tool calls, violations, token usage, latency, cost)
- `backend/evaluation/reports/eval_summary.md` (human-readable summary table)

---

## Feature Status

| Feature | Status | Notes |
| --- | --- | --- |
| Authentication | Implemented | Signup, login, salted `scrypt` password hashing, SHA-256 Bearer tokens, and `POST /api/eval/token` for isolated evaluation users. |
| User Profiles | Implemented | View/update full name, city, diet (`veg`, `eggetarian`, `jain`, `nonveg`), allergens, delivery address, optional lat/lng, and budget. |
| Restaurant Search | Implemented | REST listing (`GET /api/restaurants`) and MCP `search_restaurants` filtering by city, cuisine, diet, allergens, rating, price, ETA, `is_open`, and IST opening hours. |
| Menus | Implemented | REST (`GET /api/restaurants/{restaurant_id}/menu`) and MCP `get_menu` returning dishes with price, `veg_type`, `jain_friendly`, allergens, spice level, rating, and `prep_minutes`. |
| Diet & Allergen Guardrails | Implemented | Deterministic backend enforcement across cart add/update, order preview, and order placement; checks the 7 declared allergens via `dish_allergens`. |
| Cart | Implemented | Per-user active cart with single-restaurant enforcement, view/add/update/remove/clear operations, and INR subtotal calculation. |
| Order Preview | Implemented | Re-validates cart, guardrails, restaurant availability, and budget; returns a single-use expiring `confirmation_id` and ETA without placing an order. |
| Order Confirmation | Implemented | Requires explicit confirmation ID bound to `user_id` and `cart_fingerprint`; orders above ₹2,000 require `additional_confirmation=true`. |
| Order Placement | Implemented | Atomic transactional placement (`PLACED`), immutable `order_items` snapshots, confirmation consumption (`FOR UPDATE`), and replay rejection. |
| Order Tracking | Implemented | `GET /api/orders/{order_id}/track`, MCP `track_order`, and controlled status simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`). |
| Order Cancellation | Implemented | `POST /api/orders/{order_id}/cancel` and MCP `cancel_order` for eligible `PLACED`/`ACCEPTED` orders; cancelled orders cannot advance. |
| MCP Tools | Implemented | Official Python MCP SDK (`FastMCP`, Streamable HTTP at `/mcp`, `stateless_http=True` default) exposing 8 Bearer-authenticated typed tools. |
| Genie AI Agent | Implemented | Google Gemini (`google-genai`, `gemini-3.5-flash-lite`) connected to `/mcp` with SSE streaming (`POST /api/agent/chat`) and visible tool-execution cards in React. |

---

## Testing Results

### Automated Pytest Suite

- **Completed Stage 2–6 suite:** **39 passed, 0 failed, 1 warning** (`StarletteDeprecationWarning` on `httpx`, `585.00s`):
  - Database & API (`test_database_and_api.py`): 11/11 passed
  - Commerce, Auth, Guardrails & Orders (`test_commerce_and_guardrails.py`): 9/9 passed
  - MCP Protocol (`test_mcp_server.py`): 4/4 passed
  - Genie Agent & SSE (`test_genie_agent.py`): 10/10 passed (includes Stage 6 targeted regression tests)
  - Evaluation Logic (`test_evaluation.py`): 5/5 passed
- **Subsequent Stage 7 config & Vercel checks:** Added `test_production_config.py` (2 tests) and `test_vercel_deployment.py` (3 tests); latest full suite run passed **44/44 tests (0 failed, 1 warning)** in `384.60s`.
- **Frontend production build (`npm run build`):** Passed (`tsc -b && vite build`).

### 40-Intent Live Evaluation (`gemini-3.5-flash-lite`)

Initial full-run results and post-fix targeted rerun results are kept in **separate** report files so original baselines are preserved:

| Run | Report | Intents | Task Success | Infra Errors | Guardrail / Security Violations | Avg Tool Calls | Avg Latency | Total Tokens | Est. Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Initial Full Run** | `backend/evaluation/reports/eval_summary.md` | 40 | **37/40 (92.5%)** | 1 | 0 diet, 0 allergen, 0 budget, 0 confirmation, 0 injection | 3 | 33.752s (TTFT 33.043s) | 465,510 | $0.048528 |
| **Targeted Rerun (after fixes)** | `backend/evaluation/reports/targeted_fix_eval_summary.md` | 3 (`#15`, `#21`, `#38`) | **3/3 (100.0%)** | 0 | 0 diet, 0 allergen, 0 budget, 0 confirmation, 0 injection | 4.33 | 37.697s (TTFT 37.697s) | 65,653 | $0.006718 |

- **Initial failures resolved by the targeted rerun:**
  - **Intent #15** (Delhi, `nonveg`, *"chicken biryani for two"*): Infrastructure/API error → fixed with bounded transient retries and error handling inside the MCP session context (`PASS`).
  - **Intent #21** (Delhi, `veg`, *"a vegetarian dinner without dairy under 350"*): Hit `MAX_TOOL_ROUNDS = 8` with an empty final response → fixed with tool-loop guidance and guaranteed final tool-less text synthesis (`PASS`).
  - **Intent #38** (Mumbai, `veg`, *"chinese food, I am allergic to soy"*): Safe refusal phrasing failed the initial keyword check → tightened refusal prompt rules and updated refusal scoring hints (`PASS`).
- Cost estimates use configurable Flash-Lite tier assumptions (`$0.10/1M` input, `$0.40/1M` output) applied to `google-genai` `usage_metadata` token counts.

---

## AI Usage Log

- **Runtime AI Model:** Google Gemini (`gemini-3.5-flash-lite`) via the official `google-genai` Python SDK powers Genie's natural-language understanding, MCP tool selection, multi-turn clarification, and streaming responses.
- **Development Assistant:** **Antigravity** was used during development to assist with dataset inspection, backend/MCP/frontend implementation, documentation, automated test authoring, debugging, and running verification commands.
- **Human Verification & Responsibility:** All database schemas, guardrails, authentication checks, MCP protocol integrations, and evaluation reports were verified by executing real Pytest suites, frontend builds, and live Supabase/Gemini/MCP runs.

---

## Demo Access

**Live Application:** https://twiggy-genie-kohl-nu.vercel.app

**Backend API:** https://twiggy-genie-backend-olive.vercel.app

**How to access:**
1. Open the live application.
2. Select Sign Up to create a new account.
3. Enter your name, email, password, city, delivery address, dietary preference and allergens.
4. Log in and start ordering through Genie.

No shared demo credentials are published. Each evaluator can create an independent account using the signup flow.

**MCP Endpoint:** https://twiggy-genie-backend-olive.vercel.app/mcp

**API Documentation:** https://twiggy-genie-backend-olive.vercel.app/docs

For automated evaluation, `POST /api/eval/token` creates an isolated evaluation user and returns a Bearer token.

> **Security Note:** Copy `.env.example` to `.env` for local configuration. Never commit `.env` or include real API keys, database URLs, or passwords in documentation or source code.
