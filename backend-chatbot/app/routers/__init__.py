"""Regroupe les routers FastAPI."""

from .chat import router as chat_router
from .config import router as config_router

__all__ = ["chat_router", "config_router"]
