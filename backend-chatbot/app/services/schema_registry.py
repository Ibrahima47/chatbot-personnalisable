"""Registre du schéma de la base de données pour injection dans les prompts SQL."""

from __future__ import annotations

from typing import Dict, List, Optional

from app.core.logging import configure_logging
from app.services.db import get_pool

logger = configure_logging()

_TARGET_TABLES = [
    "infrastructures",
    "projets",
    "impact_territorial",
    "tendance_degradation",
]


class SchemaRegistry:
    """Cache le DDL des tables pour les injecter dans les prompts LLM."""

    def __init__(self) -> None:
        self._schemas: Dict[str, str] = {}
        self._table_names: List[str] = []
        self._sample_rows: Dict[str, List[dict]] = {}

    async def load(self, tables: Optional[List[str]] = None) -> None:
        """Charge le schéma depuis information_schema."""
        pool = get_pool()
        tables = tables or list(_TARGET_TABLES)
        self._table_names = []

        async with pool.acquire() as conn:
            for table in tables:
                rows = await conn.fetch(
                    """
                    SELECT column_name, data_type, is_nullable, column_default
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = $1
                    ORDER BY ordinal_position
                    """,
                    table,
                )

                if not rows:
                    logger.warning("Table '%s' introuvable dans la base.", table)
                    continue

                self._table_names.append(table)

                cols = []
                for r in rows:
                    col_def = f"  {r['column_name']} {r['data_type'].upper()}"
                    if r["is_nullable"] == "NO":
                        col_def += " NOT NULL"
                    cols.append(col_def)

                ddl = f"CREATE TABLE {table} (\n" + ",\n".join(cols) + "\n);"
                self._schemas[table] = ddl

                sample = await conn.fetch(f"SELECT * FROM {table} LIMIT 3")
                self._sample_rows[table] = [dict(r) for r in sample]

        logger.info(
            "Schéma chargé pour %s tables: %s",
            len(self._schemas),
            list(self._schemas.keys()),
        )

    def get_ddl(self, table: Optional[str] = None) -> str:
        """Retourne le DDL d'une table ou de toutes les tables."""
        if table:
            return self._schemas.get(table, "")
        return "\n\n".join(self._schemas.values())

    def get_table_names(self) -> List[str]:
        """Liste des tables connues."""
        return list(self._table_names)

    def get_sample_rows(self, table: str, limit: int = 3) -> List[dict]:
        """Retourne des exemples de lignes pour le few-shot."""
        return self._sample_rows.get(table, [])[:limit]

    def get_full_context(self) -> str:
        """Construit le contexte complet schéma + exemples pour le prompt."""
        parts: List[str] = []
        for table in self._table_names:
            ddl = self._schemas.get(table, "")
            if not ddl:
                continue
            parts.append(f"-- Table: {table}")
            parts.append(ddl)
            samples = self._sample_rows.get(table, [])
            if samples:
                parts.append(f"-- Exemples de données ({table}):")
                for row in samples[:2]:
                    cleaned = {
                        k: str(v) if v is not None else "NULL"
                        for k, v in row.items()
                    }
                    parts.append(f"--   {cleaned}")
            parts.append("")
        return "\n".join(parts)
