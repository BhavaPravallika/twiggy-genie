"""Tests verifying Vercel serverless deployment entrypoint and configuration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.mcp_server import create_mcp_server, get_mcp_stateless_http

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_vercel_files_exist_and_are_valid() -> None:
    req_file = REPO_ROOT / "requirements.txt"
    assert req_file.exists()
    assert "-r backend/requirements.txt" in req_file.read_text(encoding="utf-8")

    vercel_file = REPO_ROOT / "vercel.json"
    assert vercel_file.exists()
    config = json.loads(vercel_file.read_text(encoding="utf-8"))
    assert "rewrites" in config
    assert config["rewrites"][0]["destination"] == "/api/index"
    assert config["functions"]["api/index.py"]["maxDuration"] == 300


def test_vercel_entrypoint_exports_existing_fastapi_app() -> None:
    from api.index import app as vercel_app
    from backend.main import app as backend_app

    assert vercel_app is backend_app
    paths = set(vercel_app.openapi()["paths"].keys())
    for required_path in (
        "/health",
        "/api/restaurants",
        "/api/restaurants/{restaurant_id}/menu",
        "/api/auth/signup",
        "/api/auth/login",
        "/api/eval/token",
        "/api/profile",
        "/api/cart",
        "/api/orders",
        "/api/orders/preview",
        "/api/agent/chat",
        "/api/agent/health",
    ):
        assert required_path in paths


def test_mcp_stateless_http_default_and_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MCP_STATELESS_HTTP", raising=False)
    assert get_mcp_stateless_http() is True
    server = create_mcp_server()
    assert server.settings.stateless_http is True

    monkeypatch.setenv("MCP_STATELESS_HTTP", "false")
    assert get_mcp_stateless_http() is False
    server_stateful = create_mcp_server()
    assert server_stateful.settings.stateless_http is False
