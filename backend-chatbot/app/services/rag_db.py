"""Stockage et recherche vectorielle via pgvector dans PostgreSQL."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.core.logging import configure_logging
from app.services.db import get_pool
from app.services.llm import OllamaLLM

logger = configure_logging()

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS doc_chunks (
    id SERIAL PRIMARY KEY,
    content TEXT NOT NULL,
    source VARCHAR(512) NOT NULL,
    section VARCHAR(512),
    chunk_index INTEGER DEFAULT 0,
    embedding vector({dim}) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_doc_chunks_embedding
ON doc_chunks USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 20);
"""

_SEARCH_SQL = """
SELECT id, content, source, section, chunk_index,
       1 - (embedding <=> $1::vector) AS similarity
FROM doc_chunks
ORDER BY embedding <=> $1::vector
LIMIT $2
"""

_COUNT_SQL = "SELECT COUNT(*) FROM doc_chunks"
_TRUNCATE_SQL = "TRUNCATE doc_chunks RESTART IDENTITY"


class RAGVectorStore:
    """Gestion de la table vectorielle pour la documentation RAG."""

    def __init__(self, llm: OllamaLLM, embed_model: Optional[str] = None) -> None:
        self._llm = llm
        self._settings = get_settings()
        self._embed_model = embed_model or self._settings.OLLAMA_EMBED_MODEL or "nomic-embed-text"
        self._dim = self._settings.OLLAMA_EMBED_DIM

    async def init_table(self) -> None:
        """Crée la table doc_chunks et l'extension pgvector si nécessaire."""
        pool = get_pool()
        async with pool.acquire() as conn:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            await conn.execute(_CREATE_TABLE_SQL.format(dim=self._dim))
            count = await conn.fetchval(_COUNT_SQL)
            if count and count > 0:
                await conn.execute(_CREATE_INDEX_SQL)
            logger.info(
                "Table doc_chunks initialisée (dim=%s, rows=%s)", self._dim, count
            )

    async def insert_chunks(
        self, chunks: List[Dict[str, Any]], batch_size: int = 32
    ) -> int:
        """Insère des chunks avec leurs embeddings calculés par batch via Ollama."""
        pool = get_pool()
        total_inserted = 0

        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            texts = [c["content"] for c in batch]

            embeddings = await self._llm.embed(
                texts, model=self._embed_model
            )

            if len(embeddings) != len(batch):
                logger.error(
                    "Mismatch embeddings/chunks: %s vs %s",
                    len(embeddings),
                    len(batch),
                )
                continue

            async with pool.acquire() as conn:
                for chunk, emb in zip(batch, embeddings):
                    emb_str = "[" + ",".join(str(x) for x in emb) + "]"
                    await conn.execute(
                        """
                        INSERT INTO doc_chunks (content, source, section, chunk_index, embedding)
                        VALUES ($1, $2, $3, $4, $5::vector)
                        """,
                        chunk["content"],
                        chunk["source"],
                        chunk.get("section", ""),
                        chunk.get("chunk_index", 0),
                        emb_str,
                    )
                    total_inserted += 1

            logger.info(
                "Batch %s/%s inséré (%s chunks)",
                i // batch_size + 1,
                (len(chunks) + batch_size - 1) // batch_size,
                len(batch),
            )

        # Créer/mettre à jour l'index après insertion
        if total_inserted > 0:
            async with pool.acquire() as conn:
                await conn.execute(_CREATE_INDEX_SQL)

        logger.info("Total inséré: %s chunks", total_inserted)
        return total_inserted

    async def search(
        self, query: str, top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Recherche par similarité cosinus. Retourne les top_k chunks les plus proches."""
        k = top_k or self._settings.RAG_TOP_K
        logger.debug("[RAG] ===== RECHERCHE VECTORIELLE =====\nQuery: %s\nTop-K: %s", query, k)

        embeddings = await self._llm.embed(
            query, model=self._embed_model
        )
        if not embeddings:
            logger.error("Échec embedding pour la requête: %s", query[:50])
            return []

        query_emb = embeddings[0]
        emb_str = "[" + ",".join(str(x) for x in query_emb) + "]"

        pool = get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(_SEARCH_SQL, emb_str, k)

        results = [
            {
                "id": r["id"],
                "content": r["content"],
                "source": r["source"],
                "section": r["section"],
                "chunk_index": r["chunk_index"],
                "similarity": float(r["similarity"]),
            }
            for r in rows
        ]
        logger.debug(
            "[RAG] ===== RÉSULTATS (%s chunks) =====\n%s",
            len(results),
            "\n".join(
                f"  [{r['similarity']:.3f}] {r['source']}:{r['section']} — {r['content'][:80]}..."
                for r in results
            ) if results else "  (aucun résultat)",
        )
        return results

    async def get_count(self) -> int:
        """Nombre total de chunks indexés."""
        pool = get_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval(_COUNT_SQL) or 0

    async def clear(self) -> None:
        """Supprime tous les chunks (pour réingestion)."""
        pool = get_pool()
        async with pool.acquire() as conn:
            await conn.execute(_TRUNCATE_SQL)
        logger.info("Table doc_chunks vidée.")
