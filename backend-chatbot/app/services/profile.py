"""Chargement et gestion des profils de personnalisation du chatbot."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

PROFILES_DIR = Path(__file__).parent.parent.parent / "profiles"


@dataclass
class LLMProfileConfig:
    """Configuration LLM spécifique au profil."""

    model: str = "llama3.1:8b"
    embed_model: str = "nomic-embed-text"
    max_tokens: int = 4096
    temperature: float = 0.2


@dataclass
class SQLToolConfig:
    """Configuration de l'outil SQL."""

    enabled: bool = True
    max_rows: int = 50
    query_timeout: float = 10.0


@dataclass
class RAGToolConfig:
    """Configuration de l'outil RAG."""

    enabled: bool = True
    top_k: int = 5
    chunk_size: int = 500
    chunk_overlap: int = 50


@dataclass
class ToolsProfileConfig:
    """Configuration de tous les outils disponibles."""

    sql: SQLToolConfig = field(default_factory=SQLToolConfig)
    rag: RAGToolConfig = field(default_factory=RAGToolConfig)


@dataclass
class UIConfig:
    """Configuration de l'interface embarquée."""

    title: str = "Chatbot Assistant"
    subtitle: str = "Propulsé par Ollama"
    primary_color: str = "#14b8a6"
    placeholder: str = "Écris ta question..."
    welcome_message: str = ""


@dataclass
class ChatbotProfile:
    """Profil complet de personnalisation d'un chatbot."""

    name: str = "Assistant"
    description: str = "assistant généraliste"
    language: str = "fr"

    # Instructions métier injectées dans le prompt de synthèse
    custom_instructions: str = ""

    llm: LLMProfileConfig = field(default_factory=LLMProfileConfig)
    tools: ToolsProfileConfig = field(default_factory=ToolsProfileConfig)

    # Overrides complets des prompts (optionnels, pour cas avancés)
    # Placeholders disponibles dans agent_prompt_override :
    #   {name} {description} {tools} {schema_section}
    #   {history_section} {observations_section} {question}
    # Placeholders disponibles dans synthesis_prompt_override :
    #   {name} {description} {language} {custom_instructions_section}
    #   {history_section} {observations_section} {answer_instructions} {question}
    agent_prompt_override: str = ""
    synthesis_prompt_override: str = ""

    ui: UIConfig = field(default_factory=UIConfig)


# ── Chargement ────────────────────────────────────────────────────────────────


def load_profile(profile_name: str) -> ChatbotProfile:
    """Charge profiles/{name}.yaml fusionné sur default.yaml.

    Priorité : default.yaml < {name}.yaml < variables d'environnement.
    """
    default_path = PROFILES_DIR / "default.yaml"
    profile_path = PROFILES_DIR / f"{profile_name}.yaml"

    data: dict = {}

    # Base : profil default
    if default_path.exists():
        with open(default_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    else:
        logger.warning("Fichier profiles/default.yaml introuvable, valeurs codées en dur utilisées.")

    # Fusion avec le profil demandé
    if profile_name != "default":
        if profile_path.exists():
            with open(profile_path, encoding="utf-8") as f:
                override = yaml.safe_load(f) or {}
            data = _deep_merge(data, override)
            logger.info("Profil '%s' chargé depuis %s.", profile_name, profile_path)
        else:
            logger.warning(
                "Profil '%s' introuvable dans %s, utilisation du profil default.",
                profile_name,
                PROFILES_DIR,
            )

    return _dict_to_profile(data)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _deep_merge(base: dict, override: dict) -> dict:
    """Fusionne récursivement override dans base (override gagne)."""
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _dict_to_profile(data: dict) -> ChatbotProfile:
    """Convertit un dictionnaire YAML en ChatbotProfile typé."""
    llm_data = data.get("llm", {})
    tools_data = data.get("tools", {})
    sql_data = tools_data.get("sql", {})
    rag_data = tools_data.get("rag", {})
    ui_data = data.get("ui", {})

    return ChatbotProfile(
        name=data.get("name", "Assistant"),
        description=data.get("description", "assistant généraliste"),
        language=data.get("language", "fr"),
        custom_instructions=data.get("custom_instructions", ""),
        llm=LLMProfileConfig(
            model=llm_data.get("model", "llama3.1:8b"),
            embed_model=llm_data.get("embed_model", "nomic-embed-text"),
            max_tokens=int(llm_data.get("max_tokens", 4096)),
            temperature=float(llm_data.get("temperature", 0.2)),
        ),
        tools=ToolsProfileConfig(
            sql=SQLToolConfig(
                enabled=bool(sql_data.get("enabled", True)),
                max_rows=int(sql_data.get("max_rows", 50)),
                query_timeout=float(sql_data.get("query_timeout", 10.0)),
            ),
            rag=RAGToolConfig(
                enabled=bool(rag_data.get("enabled", True)),
                top_k=int(rag_data.get("top_k", 5)),
                chunk_size=int(rag_data.get("chunk_size", 500)),
                chunk_overlap=int(rag_data.get("chunk_overlap", 50)),
            ),
        ),
        agent_prompt_override=data.get("agent_prompt_override", ""),
        synthesis_prompt_override=data.get("synthesis_prompt_override", ""),
        ui=UIConfig(
            title=ui_data.get("title", "Chatbot Assistant"),
            subtitle=ui_data.get("subtitle", "Propulsé par Ollama"),
            primary_color=ui_data.get("primary_color", "#14b8a6"),
            placeholder=ui_data.get("placeholder", "Écris ta question..."),
            welcome_message=ui_data.get("welcome_message", ""),
        ),
    )
