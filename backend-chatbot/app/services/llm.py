"""Client minimaliste pour interagir avec Ollama (connexion persistante)."""

from __future__ import annotations

from typing import Optional

import json

import httpx


class OllamaLLM:
    """Encapsule les appels à l'API HTTP d'Ollama avec client persistant."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        max_tokens: int = 4096,
        temperature: float = 0.2,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._max_tokens = max_tokens
        self._temperature = temperature
        # Client HTTP persistant (réutilise les connexions TCP)
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

    async def close(self) -> None:
        """Ferme le client HTTP proprement."""
        await self._client.aclose()

    async def health(self) -> dict:
        """Retourne l'état de santé d'Ollama et du modèle."""
        response = await self._client.get("/api/tags")
        response.raise_for_status()
        data = response.json()
        models = {m.get("name") for m in data.get("models", [])}
        return {
            "ok": True,
            "base_url": self._base_url,
            "model": self._model,
            "model_loaded": self._model in models,
            "available_models": sorted(models),
        }

    async def generate(self, prompt: str, context: Optional[list[int]] = None) -> dict:
        """Génère une réponse synchronisée (non streamée)."""
        payload: dict = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": self._max_tokens,
                "temperature": self._temperature,
            },
        }
        if context:
            payload["context"] = context

        response = await self._client.post("/api/generate", json=payload)
        response.raise_for_status()
        return response.json()

    async def embed(
        self, text: str | list[str], model: str | None = None
    ) -> list[list[float]]:
        """Génère des embeddings via Ollama /api/embed.

        Args:
            text: texte unique ou liste de textes
            model: modèle d'embedding (défaut: nomic-embed-text)

        Returns:
            Liste de vecteurs (un par texte d'entrée)
        """
        embed_model = model or "nomic-embed-text"
        payload = {
            "model": embed_model,
            "input": text if isinstance(text, list) else [text],
        }
        response = await self._client.post("/api/embed", json=payload)
        response.raise_for_status()
        data = response.json()
        return data.get("embeddings", [])

    async def stream_generate(self, prompt: str, context: Optional[list[int]] = None):
        """Stream la génération token par token."""
        payload: dict = {
            "model": self._model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "num_predict": self._max_tokens,
                "temperature": self._temperature,
            },
        }
        if context:
            payload["context"] = context

        async with self._client.stream("POST", "/api/generate", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except Exception:
                    continue
                yield data
