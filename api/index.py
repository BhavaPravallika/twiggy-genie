"""Vercel serverless Python entrypoint exporting the existing FastAPI app."""

from backend.main import app

__all__ = ["app"]
