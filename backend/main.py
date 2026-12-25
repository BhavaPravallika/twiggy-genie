"""FastAPI application entry point for Twiggy + Genie."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.api.agent import router as agent_router
from backend.api.auth import auth_router, eval_router
from backend.api.cart import router as cart_router
from backend.api.orders import router as orders_router
from backend.api.profile import router as profile_router
from backend.api.restaurants import router as restaurants_router
from backend.database import check_db_connection
from backend.mcp_server import create_mcp_server
from backend.schemas import HealthResponse


DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def get_cors_origins() -> list[str]:
    """Parse comma-separated CORS_ORIGINS env var, preserving local dev defaults."""
    raw = (os.getenv("CORS_ORIGINS") or "").strip()
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


def create_app() -> FastAPI:
    """Create a FastAPI application with an isolated FastMCP Streamable HTTP server."""
    mcp_server = create_mcp_server()
    mcp_http_app = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        """Manage FastMCP Streamable HTTP session manager alongside FastAPI."""
        async with mcp_server.session_manager.run():
            yield

    application = FastAPI(
        title="Twiggy + Genie API",
        version="0.4.0",
        description="Backend, PostgreSQL, Auth, Commerce, Guardrails, and Remote MCP Server.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(restaurants_router)
    application.include_router(auth_router)
    application.include_router(eval_router)
    application.include_router(profile_router)
    application.include_router(cart_router)
    application.include_router(orders_router)
    application.include_router(agent_router)

    @application.get("/health", response_model=HealthResponse, tags=["health"])
    def health_check() -> HealthResponse | JSONResponse:
        """Verify application and Supabase PostgreSQL connectivity."""
        try:
            check_db_connection()
        except (RuntimeError, SQLAlchemyError):
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "degraded", "database": "unreachable"},
            )
        return HealthResponse(status="ok", database="connected")

    # Mount official MCP Streamable HTTP Starlette app at root so /mcp is served directly.
    application.mount("/", mcp_http_app)
    return application


app = create_app()
