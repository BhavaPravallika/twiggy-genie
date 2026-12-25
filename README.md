# Twiggy + Genie

AI-powered food ordering platform built with **React + Vite + TypeScript**, **FastAPI**, **Supabase PostgreSQL**, **SQLAlchemy**, the **Official Python MCP SDK (Streamable HTTP)**, and **Google Gemini (`google-genai`)**.

---

## Technology Stack

- **Frontend:** React 19, Vite, TypeScript
- **Backend:** Python 3.13, FastAPI, Uvicorn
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
# Activate virtual environment (Python 3.13)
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
