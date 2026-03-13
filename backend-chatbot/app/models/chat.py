"""Schémas Pydantic pour les échanges du chatbot."""

from typing import Any, Dict, List

from pydantic import BaseModel, Field


class HistoryEntry(BaseModel):
    """Un échange (question + réponse) dans l'historique."""

    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class ChatMessage(BaseModel):
    """Payload reçu depuis le frontend."""

    message: str = Field(..., min_length=1, max_length=2000)
    history: List[HistoryEntry] = Field(default_factory=list)


class ChatResponse(BaseModel):
    """Réponse du service chatbot."""

    answer: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    sources: List[Dict[str, Any]] = Field(default_factory=list)
