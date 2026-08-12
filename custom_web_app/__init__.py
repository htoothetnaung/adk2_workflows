"""Custom web app extensions for the ADK server."""

from .routes import register_routes
from .routes import router

__all__ = ["register_routes", "router"]
