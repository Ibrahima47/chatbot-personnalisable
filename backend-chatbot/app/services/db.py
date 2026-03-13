"""Pool de connexion asynchrone PostgreSQL pour le chatbot."""

from __future__ import annotations

import asyncio
from typing import Optional

import asyncpg

from app.config import get_settings
from app.core.logging import configure_logging

logger = configure_logging()

_pool: Optional[asyncpg.Pool] = None
_lock = asyncio.Lock()


async def init_pool() -> asyncpg.Pool:
    """Crée le pool de connexions (appelé une seule fois au startup)."""
    global _pool
    async with _lock:
        if _pool is None:
            settings = get_settings()
            _pool = await asyncpg.create_pool(
                dsn=settings.DATABASE_URL,
                min_size=settings.DB_MIN_POOL,
                max_size=settings.DB_MAX_POOL,
                command_timeout=settings.SQL_QUERY_TIMEOUT,
            )
            logger.info(
                "Pool PostgreSQL initialisé (min=%s, max=%s)",
                settings.DB_MIN_POOL,
                settings.DB_MAX_POOL,
            )
    return _pool


def get_pool() -> asyncpg.Pool:
    """Retourne le pool existant (lève si non initialisé)."""
    if _pool is None:
        raise RuntimeError("Pool PostgreSQL non initialisé. Vérifiez startup.")
    return _pool


async def close_pool() -> None:
    """Ferme proprement le pool (appelé au shutdown)."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        logger.info("Pool PostgreSQL fermé.")
