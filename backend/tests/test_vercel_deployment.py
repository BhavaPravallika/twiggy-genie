"""Tests verifying Vercel FastAPI deployment configuration."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from backend.mcp_server import create_mcp_server, get_mcp_stateless_http

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_vercel_files_exist_and_are_valid() -> None:
    req_file = REPO_ROOT / "requirements.txt"
    assert req_file.exists()
    requirements = req_file.read_text(encoding="utf-8")

    for package in (
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "psycopg",
        "mcp",
        "google-genai",
    ):
        assert package in requirements

    vercel_file = REPO_ROOT / "vercel.json"
    assert vercel_file.exists()
    config = json.loads(vercel_file.read_text(encoding="utf-8"))
    assert config["functions"]["backend/main.py"]["maxDuration"] == 300
    assert "rewrites" not in config

    pyproject_file = REPO_ROOT / "pyproject.toml"
    assert pyproject_file.exists()
    pyproject = tomllib.loads(pyproject_file.read_text(encoding="utf-8"))
    assert pyproject["tool"]["vercel"]["entrypoint"] == "backend.main:app"


def test_vercel_entrypoint_exports_existing_fastapi_app() -> None:
    from backend.main import app

    paths = set(app.openapi()["paths"].keys())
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