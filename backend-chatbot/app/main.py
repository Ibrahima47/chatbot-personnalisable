"""Entrée FastAPI du service chatbot."""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.config import get_settings
from app.core.logging import configure_logging
from app.routers import chat_router, config_router
from app.services.orchestrator import get_orchestrator, init_orchestrator
from app.services.profile import load_profile

settings = get_settings()
logger = configure_logging()

# Chargement anticipé du profil pour le titre de l'API et l'UI
_profile = load_profile(settings.CHATBOT_PROFILE)

app = FastAPI(
    title=f"{_profile.ui.title} API",
    description=f"Service chatbot IA — {_profile.description}",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.middleware("http")
async def set_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self' ws: wss:; "
        "frame-ancestors 'self' http://localhost:5173 http://127.0.0.1:5173 http://localhost:3010"
    )
    if "X-Frame-Options" in response.headers:
        del response.headers["X-Frame-Options"]
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(config_router)


@app.on_event("startup")
async def startup_event():
    """Initialisation du service."""
    logger.info("Démarrage du service chatbot — profil: %s", settings.CHATBOT_PROFILE)
    await init_orchestrator()
    app.state.orchestrator = get_orchestrator()


@app.on_event("shutdown")
async def shutdown_event():
    """Nettoyage au shutdown."""
    from app.services.db import close_pool

    if hasattr(app.state, "orchestrator"):
        await app.state.orchestrator.llm.close()
    await close_pool()
    logger.info("Service chatbot arrêté proprement.")


@app.get("/health")
async def health() -> dict:
    """Health check du service chatbot."""
    llm_status = None
    if hasattr(app.state, "orchestrator"):
        try:
            llm_status = await app.state.orchestrator.llm.health()
        except Exception:
            llm_status = {"ok": False}
    return {
        "status": "healthy",
        "service": "chatbot",
        "version": app.version,
        "profile": settings.CHATBOT_PROFILE,
        "chatbot_name": _profile.name,
        "llm": llm_status,
    }


@app.get("/ui", response_class=HTMLResponse)
async def chatbot_ui() -> str:
    """UI minimaliste pour l'iframe du chatbot, générée depuis le profil actif."""
    active_profile_id = os.environ.get("CHATBOT_PROFILE", settings.CHATBOT_PROFILE)
    profile = load_profile(active_profile_id)
    ui = profile.ui
    welcome_js = (
        f'addMsg("{ui.welcome_message}", "bot");'
        if ui.welcome_message
        else ""
    )

    return f"""<!doctype html>
<html lang="fr">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{ui.title}</title>
    <style>
      * {{ box-sizing: border-box; }}
      body {{ font-family: Arial, sans-serif; margin: 0; background: #f8fafc; color: #0f172a; }}
      .wrap {{ height: 100vh; display: flex; flex-direction: column; }}
      .header {{ padding: 16px; border-bottom: 1px solid #e2e8f0; background: #fff; }}
      .title {{ font-weight: 700; }}
      .muted {{ color: #64748b; font-size: 14px; margin-top: 4px; }}
      .messages {{ flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 12px; }}
      .msg {{ padding: 12px 14px; border-radius: 14px; max-width: 85%; line-height: 1.4; }}
      .msg.user {{ align-self: flex-end; background: {ui.primary_color}; color: #fff; }}
      .msg.bot {{ align-self: flex-start; background: #fff; border: 1px solid #e2e8f0; }}
      .footer {{ padding: 12px; border-top: 1px solid #e2e8f0; background: #fff; }}
      .row {{ display: flex; gap: 8px; }}
      textarea {{ flex: 1; resize: none; height: 44px; border-radius: 12px; border: 1px solid #cbd5f5; padding: 10px 12px; font-family: inherit; }}
      button {{ background: {ui.primary_color}; color: #fff; border: 0; border-radius: 12px; padding: 0 16px; font-weight: 600; cursor: pointer; }}
      button:disabled {{ opacity: .6; cursor: not-allowed; }}
    </style>
  </head>
  <body>
    <div class="wrap">
      <div class="header">
        <div class="title">{ui.title}</div>
        <div class="muted">{ui.subtitle}</div>
      </div>
      <div id="messages" class="messages"></div>
      <div class="footer">
        <form id="chat-form" class="row">
          <textarea id="message" placeholder="{ui.placeholder}"></textarea>
          <button id="send" type="submit">Envoyer</button>
        </form>
      </div>
    </div>
    <script>
      const form = document.getElementById('chat-form');
      const input = document.getElementById('message');
      const messages = document.getElementById('messages');
      const sendBtn = document.getElementById('send');

      const addMsg = (text, role) => {{
        const div = document.createElement('div');
        div.className = `msg ${{role}}`;
        div.textContent = text;
        messages.appendChild(div);
        messages.scrollTop = messages.scrollHeight;
      }};

      {welcome_js}

      form.addEventListener('submit', async (e) => {{
        e.preventDefault();
        const text = input.value.trim();
        if (!text) return;
        addMsg(text, 'user');
        input.value = '';
        sendBtn.disabled = true;
        try {{
          const res = await fetch('/api/chat', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ message: text }})
          }});
          if (!res.ok) throw new Error('Erreur chatbot');
          const data = await res.json();
          addMsg(data.answer || 'Réponse vide.', 'bot');
        }} catch (err) {{
          addMsg("Erreur: impossible de contacter le chatbot.", 'bot');
        }} finally {{
          sendBtn.disabled = false;
        }}
      }});
    </script>
  </body>
</html>"""


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.DEBUG,
    )
