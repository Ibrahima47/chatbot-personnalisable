"""Orchestrateur principal du chatbot — architecture agent ReAct."""

from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.config import get_settings
from app.core.logging import configure_logging
from app.models import ChatResponse
from app.services.agent import ReActAgent
from app.services.db import init_pool
from app.services.llm import OllamaLLM
from app.services.profile import ChatbotProfile, load_profile
from app.services.rag_db import RAGVectorStore
from app.services.rag_tool import RAGSearchTool
from app.services.schema_registry import SchemaRegistry
from app.services.sql_tool import SQLQueryTool
from app.services.tools import ToolRegistry

logger = configure_logging()

_orchestrator: Optional["ChatOrchestrator"] = None
_lock = asyncio.Lock()


class ChatOrchestrator:
    """Délègue le traitement à l'agent ReAct."""

    def __init__(self, agent: ReActAgent, llm: OllamaLLM, profile: ChatbotProfile) -> None:
        self.agent = agent
        self.llm = llm
        self.profile = profile

    async def handle_message(
        self, message: str, *, history: Optional[List[Dict[str, str]]] = None
    ) -> ChatResponse:
        """Point d'entrée REST (non streamé)."""
        history = history or []
        answer_parts: List[str] = []
        metadata: Dict[str, Any] = {}
        sources: List[Dict[str, Any]] = []

        async for event in self.agent.run(message, history=history):
            etype = event.get("type")
            if etype == "token":
                answer_parts.append(event.get("content", ""))
            elif etype == "done":
                metadata = event.get("metadata", {})
                sources = event.get("sources", [])
            elif etype == "error":
                return ChatResponse(
                    answer=f"Erreur : {event.get('message', 'inconnue')}",
                    metadata=metadata,
                    sources=sources,
                )

        answer = "".join(answer_parts)
        if not answer:
            answer = "Désolé, je n'ai pas pu générer de réponse. Veuillez réessayer."

        return ChatResponse(answer=answer, metadata=metadata, sources=sources)

    async def stream_message(
        self, message: str, *, history: Optional[List[Dict[str, str]]] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Point d'entrée WebSocket — relaye directement les events de l'agent."""
        history = history or []
        async for event in self.agent.run(message, history=history):
            yield event


async def init_orchestrator() -> None:
    """Initialise l'orchestrateur et toutes ses dépendances au startup."""
    global _orchestrator
    async with _lock:
        if _orchestrator is None:
            settings = get_settings()

            # ── 1. Chargement du profil ────────────────────────────────────
            profile = load_profile(settings.CHATBOT_PROFILE)
            logger.info(
                "Profil '%s' chargé : %s | modèle: %s",
                settings.CHATBOT_PROFILE,
                profile.name,
                profile.llm.model,
            )

            # ── 2. Résolution des paramètres LLM ──────────────────────────
            # Les variables d'environnement (settings) ont priorité sur le profil
            llm_model = settings.OLLAMA_MODEL or profile.llm.model
            llm_max_tokens = settings.OLLAMA_MAX_TOKENS or profile.llm.max_tokens
            llm_temperature = settings.OLLAMA_TEMPERATURE if settings.OLLAMA_TEMPERATURE is not None else profile.llm.temperature
            embed_model = settings.OLLAMA_EMBED_MODEL or profile.llm.embed_model

            logger.info(
                "LLM : model=%s | embed=%s | max_tokens=%d | temperature=%.2f",
                llm_model, embed_model, llm_max_tokens, llm_temperature,
            )

            # ── 3. Pool DB (si SQL activé) ────────────────────────────────
            if profile.tools.sql.enabled:
                await init_pool()
            else:
                logger.info("Outil SQL désactivé pour ce profil.")

            # ── 4. LLM ────────────────────────────────────────────────────
            llm = OllamaLLM(
                settings.OLLAMA_BASE_URL,
                llm_model,
                max_tokens=llm_max_tokens,
                temperature=llm_temperature,
            )

            # ── 5. Registre des outils ────────────────────────────────────
            tool_registry = ToolRegistry()
            schema_context = ""

            if profile.tools.sql.enabled:
                schema_registry = SchemaRegistry()
                try:
                    await schema_registry.load()
                    schema_context = schema_registry.get_full_context()
                except Exception as exc:
                    logger.error("Échec chargement schéma DB: %s", exc)

                sql_tool = SQLQueryTool(llm, schema_registry)
                tool_registry.register(sql_tool)

            if profile.tools.rag.enabled:
                rag_store = RAGVectorStore(llm, embed_model=embed_model)
                try:
                    await rag_store.init_table()
                except Exception as exc:
                    logger.error("Échec init table RAG: %s", exc)

                rag_tool = RAGSearchTool(
                    rag_store,
                    top_k=profile.tools.rag.top_k,
                )
                tool_registry.register(rag_tool)

            enabled_tools = [
                name for name, flag in [
                    ("sql", profile.tools.sql.enabled),
                    ("rag", profile.tools.rag.enabled),
                ] if flag
            ]
            logger.info("Outils activés : %s", enabled_tools or ["aucun"])

            # ── 6. Agent ──────────────────────────────────────────────────
            agent = ReActAgent(
                llm=llm,
                tool_registry=tool_registry,
                schema_context=schema_context,
                profile=profile,
            )

            _orchestrator = ChatOrchestrator(agent=agent, llm=llm, profile=profile)
            logger.info(
                "Orchestrateur initialisé — profil: %s | outils: %s",
                profile.name, enabled_tools,
            )


def get_orchestrator() -> ChatOrchestrator:
    """Retourne l'orchestrateur (attend son initialisation)."""
    if _orchestrator is None:
        raise RuntimeError(
            "Orchestrateur non initialisé. Vérifiez les événements startup."
        )
    return _orchestrator
