"""Database configuration and session management for Supabase PostgreSQL."""

from __future__ import annotations

import os
from collections.abc import Generator
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

# Load root .env if present; never override explicitly exported env vars.
load_dotenv(dotenv_path=ENV_PATH, override=False)


class Base(DeclarativeBase):
    """Shared declarative base for all SQLAlchemy ORM models."""


def _normalize_database_url(raw_url: str) -> URL:
    """Validate and normalize DATABASE_URL to use SQLAlchemy's psycopg driver.

    Never includes credentials in raised exception messages.
    """
    cleaned = raw_url.strip()
    if not cleaned:
        raise RuntimeError("DATABASE_URL is empty. Configure it in .env.")

    try:
        url = make_url(cleaned)
    except Exception as exc:  # pragma: no cover - defensive parsing guard
        raise RuntimeError(
            "DATABASE_URL could not be parsed. Verify its URI format in .env."
        ) from exc

    driver = url.drivername.lower()
    if driver in {"postgres", "postgresql", "postgresql+psycopg2"}:
        url = url.set(drivername="postgresql+psycopg")
    elif driver != "postgresql+psycopg":
        raise RuntimeError(
            f"Unsupported database driver '{driver}'. "
            "This project requires PostgreSQL on Supabase with psycopg."
        )

    return url


def _build_connect_args(url: URL) -> dict[str, object]:
    """Build psycopg connection arguments including Supabase SSL support."""
    connect_args: dict[str, object] = {}

    host = (url.host or "").lower()
    is_local = host in {"localhost", "127.0.0.1", "::1"}
    query_keys = {key.lower() for key in url.query.keys()}

    # Require SSL by default for remote PostgreSQL hosts (e.g., Supabase).
    if not is_local and "sslmode" not in query_keys:
        connect_args["sslmode"] = "require"

    # Disable automatic prepared statements on Supabase Transaction Pooler (port 6543)
    # to avoid PgBouncer DuplicatePreparedStatement errors with psycopg 3.
    if url.port == 6543 or "pooler.supabase.com" in host:
        connect_args["prepare_threshold"] = None

    return connect_args


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine using DATABASE_URL from .env."""
    raw_url = os.getenv("DATABASE_URL")
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Copy .env.example to .env and configure "
            "your Supabase PostgreSQL connection string."
        )

    url = _normalize_database_url(raw_url)
    connect_args = _build_connect_args(url)

    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Create and cache the SQLAlchemy session factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all registered tables if they do not already exist."""
    # Import models so metadata is populated before create_all.
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())


def check_db_connection() -> bool:
    """Verify PostgreSQL connectivity using a lightweight SELECT 1 query."""
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
