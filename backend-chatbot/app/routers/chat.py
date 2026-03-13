"""Routes REST et WebSocket pour le chatbot."""

from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from app.config import get_settings
from app.models import ChatMessage, ChatResponse
from app.services.orchestrator import ChatOrchestrator, get_orchestrator

router = APIRouter(prefix="/api/chat", tags=["Chatbot"])


@router.post("", response_model=ChatResponse)
@router.post("/", response_model=ChatResponse)
async def chat_endpoint(
    payload: ChatMessage,
    orchestrator: ChatOrchestrator = Depends(get_orchestrator),
) -> ChatResponse:
    """Point d'entrée HTTP — le client envoie l'historique dans le payload."""
    history = [{"role": h.role, "content": h.content} for h in payload.history]
    try:
        return await orchestrator.handle_message(payload.message, history=history)
    except Exception as exc:  # pragma: no cover - géré par FastAPI
        raise HTTPException(status_code=500, detail=f"Erreur chatbot: {exc}") from exc


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """Canal WebSocket — l'historique est maintenu côté serveur par session."""
    await websocket.accept()
    orchestrator = get_orchestrator()
    settings = get_settings()
    session_history: List[Dict[str, str]] = []

    try:
        while True:
            data = await websocket.receive_json()
            message = (data.get("message") or "").strip()
            if not message:
                await websocket.send_json(
                    {"error": "Message vide", "metadata": {}, "sources": []}
                )
                continue

            # Tronquer l'historique aux N derniers échanges
            max_entries = settings.MAX_HISTORY_TURNS * 2  # user + assistant
            trimmed_history = session_history[-max_entries:]

            answer_text = ""
            try:
                async for event in orchestrator.stream_message(
                    message, history=trimmed_history
                ):
                    await websocket.send_json(event)
                    # Capturer la réponse au fil du streaming
                    if event.get("type") == "token":
                        answer_text += event.get("content", "")
            except Exception as exc:
                await websocket.send_json(
                    {"type": "error", "message": str(exc)}
                )
                continue

            # Ajouter l'échange à l'historique de la session
            session_history.append({"role": "user", "content": message})
            if answer_text:
                session_history.append({"role": "assistant", "content": answer_text})

    except WebSocketDisconnect:
        return


@router.get("/ws/chat")
async def websocket_help():
    """Aide pour l'endpoint WebSocket (accès HTTP)."""
    return {
        "detail": "WebSocket endpoint. Utilisez ws://localhost:8002/ws/chat",
    }
