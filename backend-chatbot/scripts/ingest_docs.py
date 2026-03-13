"""
Ingestion de documents dans pgvector pour le RAG SENInfra.

Système à deux dossiers :
- rag-data/pending/   → Déposez vos fichiers .md, .txt et .json ici
- rag-data/ingested/  → Les fichiers sont déplacés ici après ingestion

Usage:
    python -m scripts.ingest_docs [--source /path/to/rag-data] [--clear]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List

from app.config import get_settings
from app.core.logging import configure_logging
from app.services.db import init_pool, close_pool
from app.services.llm import OllamaLLM
from app.services.profile import load_profile
from app.services.rag_db import RAGVectorStore

logger = configure_logging()

SUPPORTED_EXTENSIONS = {".md", ".txt", ".json"}


def chunk_markdown(
    text: str, source: str, chunk_size: int = 500
) -> List[Dict]:
    """Découpe un document Markdown en chunks par sections puis paragraphes."""
    chunks: List[Dict] = []

    # Découper par sections markdown (## ou ###)
    sections = re.split(r"\n(?=#{1,3}\s)", text)

    for section in sections:
        section = section.strip()
        if not section:
            continue

        # Extraire le titre de section
        lines = section.split("\n", 1)
        section_title = lines[0].strip().lstrip("#").strip()

        if len(section) <= chunk_size:
            chunks.append(
                {
                    "content": section,
                    "source": source,
                    "section": section_title,
                    "chunk_index": len(chunks),
                }
            )
        else:
            # Subdiviser par paragraphes
            paragraphs = section.split("\n\n")
            current_chunk = ""

            for para in paragraphs:
                para = para.strip()
                if not para:
                    continue

                if len(current_chunk) + len(para) + 2 <= chunk_size:
                    current_chunk += ("\n\n" + para if current_chunk else para)
                else:
                    if current_chunk:
                        chunks.append(
                            {
                                "content": current_chunk,
                                "source": source,
                                "section": section_title,
                                "chunk_index": len(chunks),
                            }
                        )
                    # Si le paragraphe seul dépasse, couper par phrases
                    if len(para) > chunk_size:
                        sentences = re.split(r"(?<=[.!?])\s+", para)
                        current_chunk = ""
                        for sent in sentences:
                            if len(current_chunk) + len(sent) + 1 <= chunk_size:
                                current_chunk += (
                                    " " + sent if current_chunk else sent
                                )
                            else:
                                if current_chunk:
                                    chunks.append(
                                        {
                                            "content": current_chunk,
                                            "source": source,
                                            "section": section_title,
                                            "chunk_index": len(chunks),
                                        }
                                    )
                                current_chunk = sent
                    else:
                        current_chunk = para

            if current_chunk:
                chunks.append(
                    {
                        "content": current_chunk,
                        "source": source,
                        "section": section_title,
                        "chunk_index": len(chunks),
                    }
                )

    return chunks


def _obj_to_text(obj: Dict[str, Any]) -> str:
    """Convertit un objet JSON en texte lisible pour l'embedding."""
    parts = []
    for key, value in obj.items():
        if isinstance(value, list):
            continue  # ignorer les champs listes (images, etc.)
        parts.append(f"{key}: {value}")
    return " | ".join(parts)


def chunk_json(text: str, source: str) -> List[Dict]:
    """Découpe un fichier JSON (tableau d'objets) en chunks textuels.

    Chaque objet JSON devient un chunk avec une représentation textuelle
    lisible pour l'embedding vectoriel.
    """
    data = json.loads(text)
    chunks: List[Dict] = []

    if isinstance(data, list):
        for i, obj in enumerate(data):
            if not isinstance(obj, dict):
                continue
            content = _obj_to_text(obj)
            section = obj.get("name") or obj.get("nom") or f"item_{i}"
            chunks.append({
                "content": content,
                "source": source,
                "section": str(section),
                "chunk_index": i,
            })
    elif isinstance(data, dict):
        # JSON unique → un seul chunk
        content = _obj_to_text(data)
        chunks.append({
            "content": content,
            "source": source,
            "section": data.get("name") or data.get("nom") or source,
            "chunk_index": 0,
        })

    return chunks


async def ingest_documents(base_dir: Path, clear: bool = False) -> None:
    """Ingestion : scanne pending/ → chunk → embed → store → déplace vers ingested/."""
    settings = get_settings()
    profile = load_profile(settings.CHATBOT_PROFILE)

    pending_dir = base_dir / "pending"
    ingested_dir = base_dir / "ingested"
    pending_dir.mkdir(parents=True, exist_ok=True)
    ingested_dir.mkdir(parents=True, exist_ok=True)

    # Résolution des paramètres LLM (env > profil)
    llm_model = settings.OLLAMA_MODEL or profile.llm.model
    llm_max_tokens = settings.OLLAMA_MAX_TOKENS or profile.llm.max_tokens
    embed_model = settings.OLLAMA_EMBED_MODEL or profile.llm.embed_model
    chunk_size = profile.tools.rag.chunk_size or settings.RAG_CHUNK_SIZE

    logger.info(
        "Ingestion — profil: %s | embed: %s | chunk_size: %s",
        settings.CHATBOT_PROFILE, embed_model, chunk_size,
    )

    # Initialiser pool DB
    await init_pool()

    # Initialiser le LLM (pour embeddings)
    llm = OllamaLLM(
        settings.OLLAMA_BASE_URL,
        llm_model,
        max_tokens=llm_max_tokens,
    )

    # Initialiser le vector store
    store = RAGVectorStore(llm, embed_model=embed_model)
    await store.init_table()

    if clear:
        await store.clear()
        logger.info("Table doc_chunks vidée.")
        # Remettre les fichiers ingérés dans pending
        for f in ingested_dir.iterdir():
            if f.suffix in SUPPORTED_EXTENSIONS:
                shutil.move(str(f), str(pending_dir / f.name))
                logger.info("  %s → pending/", f.name)

    # Lister les fichiers en attente
    pending_files = sorted(
        f for f in pending_dir.iterdir() if f.suffix in SUPPORTED_EXTENSIONS
    )

    if not pending_files:
        logger.info("Aucun fichier en attente dans %s", pending_dir)
        await close_pool()
        return

    logger.info("%s fichier(s) en attente d'ingestion", len(pending_files))

    for doc_file in pending_files:
        logger.info("Traitement de %s", doc_file.name)
        try:
            text = doc_file.read_text(encoding="utf-8")
        except Exception as exc:
            logger.error("Impossible de lire %s: %s", doc_file.name, exc)
            continue

        if doc_file.suffix == ".json":
            file_chunks = chunk_json(text, source=doc_file.name)
        else:
            file_chunks = chunk_markdown(
                text,
                source=doc_file.name,
                chunk_size=chunk_size,
            )

        if not file_chunks:
            logger.warning("Aucun chunk extrait de %s", doc_file.name)
            continue

        logger.info("  %s chunks extraits", len(file_chunks))

        try:
            inserted = await store.insert_chunks(file_chunks)
            logger.info("  %s chunks insérés", inserted)
            # Déplacer vers ingested/
            shutil.move(str(doc_file), str(ingested_dir / doc_file.name))
            logger.info("  %s → ingested/", doc_file.name)
        except Exception as exc:
            logger.error("Erreur lors de l'ingestion de %s: %s", doc_file.name, exc)

    total = await store.get_count()
    logger.info("Ingestion terminée. Total chunks en base: %s", total)

    await close_pool()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingestion des documents SENInfra dans pgvector."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Répertoire racine rag-data/ (contient pending/ et ingested/).",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Vider la table et réingérer tous les fichiers.",
    )
    args = parser.parse_args()
    base_dir = args.source or get_settings().RAG_DOCS_DIR
    asyncio.run(ingest_documents(base_dir, args.clear))


if __name__ == "__main__":
    main()
