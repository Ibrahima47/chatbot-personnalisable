"""Configuration centralisée du service chatbot."""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Paramètres chargés via variables d'environnement ou .env.

    Priorité de résolution des valeurs LLM :
      1. Variable d'environnement (OLLAMA_MODEL, etc.)
      2. Profil YAML  (appliqué dans orchestrator.py)
      3. Valeur par défaut ci-dessous
    """

    # ── Serveur ──────────────────────────────────────────────────────────────
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8002
    DEBUG: bool = True

    # ── Profil de personnalisation ────────────────────────────────────────────
    # Nom du fichier YAML dans backend-chatbot/profiles/ (sans extension)
    CHATBOT_PROFILE: str = "default"

    # ── Autres services ───────────────────────────────────────────────────────
    BACKEND_API_URL: str = "http://localhost:8000"
    ML_SERVICE_URL: str = "http://localhost:8001"
    VECTORSTORE_PATH: Path = Path("../rag-data")

    # ── Ollama ────────────────────────────────────────────────────────────────
    OLLAMA_BASE_URL: str = "http://ollama:11434"
    # Si non défini (None), le modèle du profil YAML est utilisé
    OLLAMA_MODEL: Optional[str] = None
    OLLAMA_MAX_TOKENS: Optional[int] = None
    OLLAMA_TEMPERATURE: Optional[float] = None
    OLLAMA_EMBED_MODEL: Optional[str] = None
    OLLAMA_EMBED_DIM: int = 768

    # ── Base de données ───────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql://user:pass@postgres:5432/mydb"
    DB_MIN_POOL: int = 2
    DB_MAX_POOL: int = 10

    # ── RAG ───────────────────────────────────────────────────────────────────
    RAG_DOCS_DIR: Path = Path("/app/rag-data")
    RAG_CHUNK_SIZE: int = 500
    RAG_CHUNK_OVERLAP: int = 50

    # ── SQL Tool ──────────────────────────────────────────────────────────────
    SQL_QUERY_TIMEOUT: float = 10.0
    SQL_MAX_ROWS: int = 50

    # ── Historique conversationnel ────────────────────────────────────────────
    MAX_HISTORY_TURNS: int = 5

    # ── Agent ─────────────────────────────────────────────────────────────────
    AGENT_MAX_ITERATIONS: int = 3

    # ── CORS ──────────────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: str = ",".join(
        [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://localhost:3010",
            "http://172.23.0.1:5173",
            "http://172.18.0.5:5173",
        ]
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

    @property
    def cors_origins(self) -> List[str]:
        """Retourne la liste d'origines CORS autorisées."""
        return [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retourne l'instance unique des paramètres."""
    settings = Settings()
    settings.VECTORSTORE_PATH.mkdir(parents=True, exist_ok=True)
    return settings
