"""Vercel-detected ASGI entry. Re-exports the gateway app."""

from gateway.main import app

__all__ = ["app"]
