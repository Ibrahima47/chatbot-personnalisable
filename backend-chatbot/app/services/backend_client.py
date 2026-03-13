"""Client HTTP vers l'API backend principale."""

from __future__ import annotations

import httpx


class BackendClient:
    """Client minimal pour communiquer avec le backend FastAPI."""

    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def get_health(self) -> dict:
        """Récupère l'état de santé du backend."""
        async with httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
        ) as client:
            response = await client.get("/health")
            response.raise_for_status()
            return response.json()
