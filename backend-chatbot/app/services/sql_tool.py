"""Outil SQL : validation, exécution et autocorrection des requêtes générées par l'agent."""

from __future__ import annotations

import json
from typing import Any, Dict

from app.config import get_settings
from app.core.logging import configure_logging
from app.services.db import get_pool
from app.services.llm import OllamaLLM
from app.services.schema_registry import SchemaRegistry
from app.services.sql_guard import validate_sql
from app.services.tools import BaseTool, ToolName, ToolResult

logger = configure_logging()

MAX_SQL_RETRIES = 2

_SQL_CORRECTION_PROMPT = """\
La requête SQL suivante a échoué lors de l'exécution sur PostgreSQL.

Requête échouée:
{sql}

Erreur PostgreSQL:
{error}

Schéma de la base:
{schema}

Corrige la requête SQL pour résoudre l'erreur. Retourne UNIQUEMENT la requête SQL corrigée, sans explication, sans markdown.

SQL corrigée:"""


class SQLQueryTool(BaseTool):
    """Valide, exécute et autocorrige les requêtes SQL générées par l'agent."""

    name = ToolName.SQL_QUERY
    description = (
        "Exécute une requête SQL SELECT sur la base PostgreSQL SENInfra. "
        "Utilise-le pour les questions sur des données chiffrées "
        "(comptages, budgets, listes, statistiques, filtres par région/type/état)."
    )

    def __init__(self, llm: OllamaLLM, schema_registry: SchemaRegistry) -> None:
        self._llm = llm
        self._schema = schema_registry
        self._settings = get_settings()

    async def execute(self, sql: str) -> ToolResult:
        """Valide et exécute le SQL fourni par l'agent, avec autocorrection si erreur.

        Args:
            sql: Requête SQL SELECT générée par l'agent.

        Returns:
            ToolResult avec l'observation formatée pour le prompt de synthèse.
        """
        schema_ctx = self._schema.get_full_context()
        current_sql = sql

        for attempt in range(1 + MAX_SQL_RETRIES):
            # 1. Valider
            validation = validate_sql(current_sql)
            if not validation.valid:
                logger.warning(
                    "[SQL_TOOL] SQL rejetée (tentative %s): %s -- %s",
                    attempt + 1, current_sql[:80], validation.error,
                )
                if attempt < MAX_SQL_RETRIES:
                    corrected = await self._correct_sql(
                        current_sql, validation.error or "", schema_ctx
                    )
                    if corrected:
                        current_sql = corrected
                        continue
                return ToolResult(
                    tool=self.name,
                    success=False,
                    observation=f"Erreur SQL: {validation.error}",
                    data={"sql": current_sql, "error": validation.error},
                )

            # 2. Exécuter
            pool = get_pool()
            try:
                async with pool.acquire() as conn:
                    await conn.execute(
                        f"SET statement_timeout = '{int(self._settings.SQL_QUERY_TIMEOUT * 1000)}'"
                    )
                    rows = await conn.fetch(validation.sql)
                    result_rows = [dict(r) for r in rows[: self._settings.SQL_MAX_ROWS]]

                    logger.debug(
                        "[SQL_TOOL] Exécution OK (tentative %s) — SQL: %s — %s lignes",
                        attempt + 1, validation.sql[:80], len(result_rows),
                    )

                    observation = self._format_observation(validation.sql, result_rows)
                    return ToolResult(
                        tool=self.name,
                        success=True,
                        observation=observation,
                        data={
                            "sql": validation.sql,
                            "rows": result_rows,
                            "row_count": len(result_rows),
                            "retries": attempt,
                        },
                    )
            except Exception as exc:
                exec_error = str(exc)
                logger.warning(
                    "[SQL_TOOL] Erreur exécution (tentative %s): %s",
                    attempt + 1, exec_error,
                )
                if attempt < MAX_SQL_RETRIES:
                    corrected = await self._correct_sql(
                        validation.sql, exec_error, schema_ctx
                    )
                    if corrected:
                        current_sql = corrected
                        continue
                return ToolResult(
                    tool=self.name,
                    success=False,
                    observation=f"Erreur exécution SQL: {exec_error}",
                    data={"sql": validation.sql, "error": exec_error},
                )

        return ToolResult(
            tool=self.name,
            success=False,
            observation="Échec SQL après toutes les tentatives.",
            data={"sql": current_sql, "error": "Max retries atteint"},
        )

    async def _correct_sql(
        self, failed_sql: str, error: str, schema: str
    ) -> str | None:
        """Demande au LLM de corriger une requête SQL échouée."""
        prompt = _SQL_CORRECTION_PROMPT.format(
            sql=failed_sql, error=error, schema=schema,
        )
        logger.debug("[SQL_TOOL] Prompt correction:\n%s", prompt[:200])
        try:
            response = await self._llm.generate(prompt)
            corrected = (response.get("response") or "").strip()
            if corrected:
                logger.debug("[SQL_TOOL] SQL corrigée: %s", corrected[:100])
                return corrected
        except Exception as exc:
            logger.error("[SQL_TOOL] Erreur correction: %s", exc)
        return None

    @staticmethod
    def _format_observation(sql: str, rows: list[Dict[str, Any]]) -> str:
        """Formate les résultats SQL en texte lisible pour le prompt de synthèse."""
        parts = [
            f"Requête exécutée: {sql}",
            f"Nombre de résultats: {len(rows)}",
        ]
        if rows:
            parts.append("Résultats:")
            for row in rows[:20]:
                cleaned = {
                    k: str(v) if v is not None else "NULL"
                    for k, v in row.items()
                }
                parts.append(f"  - {json.dumps(cleaned, ensure_ascii=False)}")
        else:
            parts.append("Aucun résultat trouvé.")
        return "\n".join(parts)
