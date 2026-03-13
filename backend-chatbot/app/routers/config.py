"""Router de gestion des profils de configuration du chatbot."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import yaml
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app.config import get_settings
from app.services.profile import PROFILES_DIR

router = APIRouter(prefix="/api/config", tags=["config"])

# Chemin vers backend-chatbot/.env (3 niveaux au-dessus de ce fichier)
_ENV_FILE = Path(__file__).parent.parent.parent / ".env"


# ── Schémas Pydantic ──────────────────────────────────────────────────────────


class LLMConfig(BaseModel):
    model: str = "llama3.1:8b"
    embed_model: str = "nomic-embed-text"
    max_tokens: int = 4096
    temperature: float = 0.2


class SQLConfig(BaseModel):
    enabled: bool = True
    max_rows: int = 50
    query_timeout: float = 10.0


class RAGConfig(BaseModel):
    enabled: bool = True
    top_k: int = 5
    chunk_size: int = 500
    chunk_overlap: int = 50


class ToolsConfig(BaseModel):
    sql: SQLConfig = SQLConfig()
    rag: RAGConfig = RAGConfig()


class UIConfig(BaseModel):
    title: str = "Chatbot Assistant"
    subtitle: str = "Propulsé par Ollama"
    primary_color: str = "#14b8a6"
    placeholder: str = "Écris ta question..."
    welcome_message: str = ""


class ProfilePayload(BaseModel):
    name: str
    description: str = "assistant généraliste"
    language: str = "fr"
    custom_instructions: str = ""
    llm: LLMConfig = LLMConfig()
    tools: ToolsConfig = ToolsConfig()
    ui: UIConfig = UIConfig()
    agent_prompt_override: str = ""
    synthesis_prompt_override: str = ""


# ── Helpers ───────────────────────────────────────────────────────────────────


def _slugify(name: str) -> str:
    """Convertit un nom en identifiant de fichier safe."""
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_-]+", "_", slug)
    slug = slug.strip("_")
    return slug or "profil"


def _read_active_profile() -> str:
    """Lit CHATBOT_PROFILE depuis backend-chatbot/.env."""
    if not _ENV_FILE.exists():
        return "default"
    for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("CHATBOT_PROFILE="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "default"


def _update_env_profile(profile_id: str) -> None:
    """Écrit ou met à jour CHATBOT_PROFILE dans backend-chatbot/.env."""
    if _ENV_FILE.exists():
        lines = _ENV_FILE.read_text(encoding="utf-8").splitlines()
        updated = False
        new_lines = []
        for line in lines:
            if line.strip().startswith("CHATBOT_PROFILE="):
                new_lines.append(f"CHATBOT_PROFILE={profile_id}")
                updated = True
            else:
                new_lines.append(line)
        if not updated:
            new_lines.append(f"CHATBOT_PROFILE={profile_id}")
        _ENV_FILE.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    else:
        _ENV_FILE.write_text(f"CHATBOT_PROFILE={profile_id}\n", encoding="utf-8")


def _payload_to_dict(payload: ProfilePayload) -> Dict[str, Any]:
    """Convertit un ProfilePayload en dict YAML-serializable."""
    return {
        "name": payload.name,
        "description": payload.description,
        "language": payload.language,
        "custom_instructions": payload.custom_instructions,
        "llm": {
            "model": payload.llm.model,
            "embed_model": payload.llm.embed_model,
            "max_tokens": payload.llm.max_tokens,
            "temperature": payload.llm.temperature,
        },
        "tools": {
            "sql": {
                "enabled": payload.tools.sql.enabled,
                "max_rows": payload.tools.sql.max_rows,
                "query_timeout": payload.tools.sql.query_timeout,
            },
            "rag": {
                "enabled": payload.tools.rag.enabled,
                "top_k": payload.tools.rag.top_k,
                "chunk_size": payload.tools.rag.chunk_size,
                "chunk_overlap": payload.tools.rag.chunk_overlap,
            },
        },
        "ui": {
            "title": payload.ui.title,
            "subtitle": payload.ui.subtitle,
            "primary_color": payload.ui.primary_color,
            "placeholder": payload.ui.placeholder,
            "welcome_message": payload.ui.welcome_message,
        },
        "agent_prompt_override": payload.agent_prompt_override,
        "synthesis_prompt_override": payload.synthesis_prompt_override,
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.get("/profiles")
async def list_profiles() -> List[Dict[str, Any]]:
    """Liste tous les profils *.yaml disponibles."""
    active = _read_active_profile()
    profiles = []
    if PROFILES_DIR.exists():
        for yaml_file in sorted(PROFILES_DIR.glob("*.yaml")):
            profile_id = yaml_file.stem
            try:
                with open(yaml_file, encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
            except Exception:
                data = {}
            profiles.append(
                {
                    "id": profile_id,
                    "name": data.get("name", profile_id),
                    "description": data.get("description", ""),
                    "active": profile_id == active,
                }
            )
    return profiles


@router.get("/profiles/{profile_id}")
async def get_profile(profile_id: str) -> Dict[str, Any]:
    """Retourne le contenu d'un profil YAML en JSON."""
    yaml_file = PROFILES_DIR / f"{profile_id}.yaml"
    if not yaml_file.exists():
        raise HTTPException(status_code=404, detail=f"Profil '{profile_id}' introuvable.")
    with open(yaml_file, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    data["_id"] = profile_id
    return data


@router.post("/profiles", status_code=201)
async def create_profile(payload: ProfilePayload) -> Dict[str, Any]:
    """Crée un nouveau profil YAML."""
    profile_id = _slugify(payload.name)
    yaml_file = PROFILES_DIR / f"{profile_id}.yaml"
    if yaml_file.exists():
        raise HTTPException(
            status_code=409, detail=f"Un profil avec l'id '{profile_id}' existe déjà."
        )
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    data = _payload_to_dict(payload)
    with open(yaml_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    return {"id": profile_id, "name": payload.name, "created": True}


@router.put("/profiles/{profile_id}")
async def update_profile(profile_id: str, payload: ProfilePayload) -> Dict[str, Any]:
    """Met à jour un profil YAML existant. Le profil 'default' peut être modifié."""
    yaml_file = PROFILES_DIR / f"{profile_id}.yaml"
    if not yaml_file.exists():
        raise HTTPException(status_code=404, detail=f"Profil '{profile_id}' introuvable.")
    data = _payload_to_dict(payload)
    with open(yaml_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    return {"id": profile_id, "name": payload.name, "updated": True}


@router.delete("/profiles/{profile_id}")
async def delete_profile(profile_id: str) -> Response:
    """Supprime un profil YAML. Le profil 'default' ne peut pas être supprimé."""
    if profile_id == "default":
        raise HTTPException(status_code=403, detail="Le profil 'default' ne peut pas être supprimé.")
    yaml_file = PROFILES_DIR / f"{profile_id}.yaml"
    if not yaml_file.exists():
        raise HTTPException(status_code=404, detail=f"Profil '{profile_id}' introuvable.")
    yaml_file.unlink()
    return Response(status_code=204)


@router.post("/profiles/{profile_id}/activate")
async def activate_profile(profile_id: str) -> Dict[str, Any]:
    """Active un profil en écrivant CHATBOT_PROFILE dans backend-chatbot/.env."""
    yaml_file = PROFILES_DIR / f"{profile_id}.yaml"
    if not yaml_file.exists():
        raise HTTPException(status_code=404, detail=f"Profil '{profile_id}' introuvable.")
    _update_env_profile(profile_id)
    os.environ["CHATBOT_PROFILE"] = profile_id
    get_settings.cache_clear()
    return {
        "activated": profile_id,
        "message": "Profil activé.",
    }


@router.get("/ollama/models")
async def list_ollama_models() -> Dict[str, Any]:
    """Retourne la liste des modèles disponibles sur Ollama."""
    settings = get_settings()
    url = f"{settings.OLLAMA_BASE_URL}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
            models = [m["name"] for m in data.get("models", [])]
            return {"models": models}
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Impossible de contacter Ollama : {exc}",
        )
