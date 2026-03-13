"""Outil RAG : recherche documentaire par similarité sémantique."""

from __future__ import annotations

from app.core.logging import configure_logging
from app.services.rag_db import RAGVectorStore
from app.services.tools import BaseTool, ToolName, ToolResult

logger = configure_logging()


class RAGSearchTool(BaseTool):
    """Recherche documentaire par similarité sémantique via pgvector."""

    name = ToolName.RAG_SEARCH
    description = (
        "Recherche dans la documentation par similarité sémantique. "
        "Utilise-le pour les questions sur les méthodologies, le fonctionnement, "
        "les guides, l'architecture ou les définitions."
    )

    def __init__(self, rag_store: RAGVectorStore, top_k: int = 5) -> None:
        self._rag_store = rag_store
        self._top_k = top_k

    async def execute(self, query: str) -> ToolResult:
        """Recherche les chunks les plus similaires à la requête.

        Args:
            query: Mots-clés ou question pour la recherche sémantique.

        Returns:
            ToolResult avec les chunks documentaires formatés.
        """
        try:
            results = await self._rag_store.search(query, top_k=self._top_k)
        except Exception as exc:
            logger.error("[RAG_TOOL] Erreur recherche: %s", exc)
            return ToolResult(
                tool=self.name,
                success=False,
                observation=f"Erreur recherche documentaire: {exc}",
                data={"error": str(exc)},
            )

        if not results:
            return ToolResult(
                tool=self.name,
                success=True,
                observation="Aucun document pertinent trouvé dans la base documentaire.",
                data={"chunks_found": 0},
            )

        # Formater les chunks en texte lisible pour le prompt de synthèse
        parts = [f"Documentation pertinente ({len(results)} résultats):"]
        sources = []
        for chunk in results:
            parts.append(
                f"\n[Source: {chunk['source']} | Section: {chunk['section']} | "
                f"Similarité: {chunk['similarity']:.2f}]"
            )
            parts.append(chunk["content"])
            sources.append({
                "type": "documentation",
                "source": chunk["source"],
                "section": chunk["section"],
                "similarity": chunk["similarity"],
            })

        return ToolResult(
            tool=self.name,
            success=True,
            observation="\n".join(parts),
            data={
                "chunks_found": len(results),
                "top_similarity": results[0]["similarity"],
                "sources": sources,
            },
        )
