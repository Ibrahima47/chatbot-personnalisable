"""Validation et protection des requêtes SQL générées par le LLM."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.core.logging import configure_logging

logger = configure_logging()

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|"
    r"EXECUTE|EXEC|COPY|VACUUM|REINDEX|CLUSTER|"
    r"INTO\s+OUTFILE|LOAD\s+DATA|pg_sleep|pg_read_file)\b",
    re.IGNORECASE,
)

_VALID_START = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)

ALLOWED_TABLES = frozenset(
    {"infrastructures", "projets", "impact_territorial", "tendance_degradation"}
)


@dataclass
class SQLValidationResult:
    """Résultat de la validation SQL."""

    valid: bool
    sql: str
    error: Optional[str] = None


def validate_sql(raw_sql: str) -> SQLValidationResult:
    """
    Valide une requête SQL générée par le LLM.

    Règles:
    1. Doit commencer par SELECT ou WITH
    2. Aucun mot-clé de mutation
    3. Pas de commentaires SQL
    4. Pas de point-virgule multiples (injection)
    5. Tables référencées doivent être dans la whitelist
    """
    sql = raw_sql.strip()

    # Retirer les blocs markdown ```sql ... ```
    if sql.startswith("```"):
        lines = sql.split("\n")
        lines = [line for line in lines if not line.strip().startswith("```")]
        sql = "\n".join(lines).strip()

    # Retirer le point-virgule final unique
    if sql.endswith(";"):
        sql = sql[:-1].strip()

    if not _VALID_START.match(sql):
        return SQLValidationResult(
            valid=False,
            sql=sql,
            error="La requête doit commencer par SELECT ou WITH.",
        )

    match = _FORBIDDEN_KEYWORDS.search(sql)
    if match:
        return SQLValidationResult(
            valid=False,
            sql=sql,
            error=f"Mot-clé interdit détecté: {match.group()}",
        )

    if "--" in sql or "/*" in sql:
        return SQLValidationResult(
            valid=False,
            sql=sql,
            error="Les commentaires SQL ne sont pas autorisés.",
        )

    if ";" in sql:
        return SQLValidationResult(
            valid=False,
            sql=sql,
            error="Les requêtes multi-statement ne sont pas autorisées.",
        )

    table_refs = re.findall(
        r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql, re.IGNORECASE
    )
    for table in table_refs:
        if table.lower() not in ALLOWED_TABLES:
            return SQLValidationResult(
                valid=False,
                sql=sql,
                error=f"Table non autorisée: {table}",
            )

    logger.debug("SQL validée: %s", sql[:100])
    return SQLValidationResult(valid=True, sql=sql)
