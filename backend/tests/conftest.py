"""Shared Pytest fixtures for database and API verification tests."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.database import check_db_connection, get_session_factory
from backend.main import create_app


@pytest.fixture(scope="session")
def ensure_db_configured() -> None:
    """Ensure DATABASE_URL is configured and reachable before running DB tests."""
    if not os.getenv("DATABASE_URL"):
        pytest.fail(
            "DATABASE_URL is not configured. Copy .env.example to .env and set "
            "your Supabase PostgreSQL connection string before running tests."
        )
    try:
        check_db_connection()
    except Exception as exc:
        pytest.fail(f"Could not connect to PostgreSQL database: {type(exc).__name__}")


@pytest.fixture()
def db_session(ensure_db_configured: None) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session against the configured Supabase PostgreSQL DB."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(ensure_db_configured: None) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to a fresh application instance."""
    with TestClient(create_app()) as test_client:
        yield test_client
