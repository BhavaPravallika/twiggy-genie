"""Tests for Stage 7 production environment configuration helpers."""

from __future__ import annotations

import pytest

from backend.main import create_app, get_cors_origins
from backend.mcp_server import (
    create_mcp_server,
    get_mcp_allowed_hosts,
    get_mcp_auth_urls,
)


def test_cors_origins_defaults_and_env_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert get_cors_origins() == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://app.example.com/, https://staging.example.com",
    )
    assert get_cors_origins() == [
        "https://app.example.com",
        "https://staging.example.com",
    ]

    # create_app builds cleanly with custom CORS_ORIGINS
    app = create_app()
    assert app is not None


def test_mcp_allowed_hosts_and_auth_urls_defaults_and_env_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MCP_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("MCP_PUBLIC_BASE_URL", raising=False)
    monkeypatch.delenv("MCP_SERVER_URL", raising=False)

    assert get_mcp_allowed_hosts() == [
        "127.0.0.1:*",
        "localhost:*",
        "[::1]:*",
        "testserver",
    ]
    assert get_mcp_auth_urls() == (
        "http://127.0.0.1:8000",
        "http://127.0.0.1:8000/mcp",
    )

    monkeypatch.setenv(
        "MCP_ALLOWED_HOSTS",
        "api.example.com, 127.0.0.1:*",
    )
    monkeypatch.setenv("MCP_PUBLIC_BASE_URL", "https://api.example.com/")
    monkeypatch.setenv("MCP_SERVER_URL", "https://api.example.com/mcp")

    assert get_mcp_allowed_hosts() == ["api.example.com", "127.0.0.1:*"]
    assert get_mcp_auth_urls() == (
        "https://api.example.com",
        "https://api.example.com/mcp",
    )

    mcp = create_mcp_server()
    assert mcp.settings.transport_security is not None
    assert mcp.settings.transport_security.allowed_hosts == [
        "api.example.com",
        "127.0.0.1:*",
    ]
    assert str(mcp.settings.auth.issuer_url).rstrip("/") == "https://api.example.com"
    assert str(mcp.settings.auth.resource_server_url) == "https://api.example.com/mcp"
