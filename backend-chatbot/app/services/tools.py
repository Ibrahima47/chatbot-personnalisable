"""Abstraction des outils pour l'agent ReAct."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List


class ToolName(str, Enum):
    SQL_QUERY = "sql_query"
    RAG_SEARCH = "rag_search"
    ANSWER = "answer"


@dataclass
class AgentAction:
    """Action décidée par l'agent."""

    tool: ToolName
    input: str
    reasoning: str = ""


@dataclass
class ToolResult:
    """Résultat d'exécution d'un outil."""

    tool: ToolName
    success: bool
    observation: str  # Texte injecté dans le prompt suivant
    data: Dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """Interface commune pour tous les outils de l'agent."""

    name: ToolName
    description: str

    @abstractmethod
    async def execute(self, tool_input: str) -> ToolResult:
        """Exécute l'outil avec l'entrée fournie par l'agent."""


class ToolRegistry:
    """Registre des outils disponibles pour l'agent."""

    def __init__(self) -> None:
        self._tools: Dict[ToolName, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Enregistre un outil."""
        self._tools[tool.name] = tool

    def get(self, name: ToolName) -> BaseTool:
        """Retourne un outil par son nom."""
        if name not in self._tools:
            raise KeyError(f"Outil inconnu: {name}")
        return self._tools[name]

    def has_tools(self) -> bool:
        """Retourne True si au moins un outil (hors ANSWER) est enregistré."""
        return bool(self._tools)

    def get_descriptions(self) -> str:
        """Retourne la description de tous les outils pour le prompt agent."""
        lines: List[str] = []
        for i, tool in enumerate(self._tools.values(), 1):
            lines.append(f"{i}. {tool.name.value} : {tool.description}")
        return "\n".join(lines)
