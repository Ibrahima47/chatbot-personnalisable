"""Expose les modèles Pydantic utilisés par le service."""

from .chat import ChatMessage, ChatResponse, HistoryEntry

__all__ = ["ChatMessage", "ChatResponse", "HistoryEntry"]
