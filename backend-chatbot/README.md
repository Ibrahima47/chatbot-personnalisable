# SENInfra Chatbot Service

Service FastAPI autonome qui expose un chatbot et servira de point d’entrée pour les agents IA locaux de SENInfra. Cette première itération fournit l’ossature (configuration, API, orchestrateur) afin d’y brancher ensuite les modèles locaux (LLM, RAG, STT/TTS).

## Fonctionnalités existantes

- API FastAPI (`/api/chat`) pour envoyer un message texte et recevoir une réponse structurée.
- WebSocket (`/ws/chat`) pour une conversation temps réel.
- Orchestrateur extensible responsable d’agréger les appels vers les autres services (backend principal, futur moteur ML/RAG).
- Client HTTP asynchrone vers l’API backend existante (health check pour l’instant).
- Script d’ingestion prêt à être complété pour indexer la documentation localement.

## Structure

```
backend-chatbot/
├── app/
│   ├── config.py          # Gestion des paramètres via variables d’environnement
│   ├── core/
│   │   └── logging.py     # Configuration du logger
│   ├── main.py            # Entrée FastAPI
│   ├── models/
│   │   └── chat.py        # Schémas Pydantic
│   ├── routers/
│   │   └── chat.py        # Routes REST + WebSocket
│   └── services/
│       ├── backend_client.py   # Client HTTP vers le backend FastAPI
│       ├── llm.py              # Client Ollama/local LLM
│       └── orchestrator.py     # Gestion des échanges + promptage
├── scripts/
│   └── ingest_docs.py     # Squelette pour le pipeline RAG local
├── requirements.txt
├── Dockerfile
└── README.md
```

## Variables d’environnement principales

| Variable | Description | Valeur par défaut |
| --- | --- | --- |
| `API_HOST` | Hôte exposé par FastAPI | `0.0.0.0` |
| `API_PORT` | Port HTTP | `8002` |
| `DEBUG` | Mode debug | `True` |
| `BACKEND_API_URL` | URL du backend FastAPI principal | `http://localhost:8000` |
| `ML_SERVICE_URL` | URL future du microservice ML | `http://localhost:8001` |
| `VECTORSTORE_PATH` | Répertoire des embeddings/documents | `../rag-data` |
| `ALLOWED_ORIGINS` | Liste d’origines CORS (séparée par des virgules) | `http://localhost:5173` |
| `OLLAMA_BASE_URL` | Endpoint Ollama (HTTP) | `http://ollama:11434` |
| `OLLAMA_MODEL` | Nom du modèle à charger côté Ollama | `llama3.2:latest` |

Un exemple est disponible dans `.env.example`.

## Lancement en local

```bash
cd backend-chatbot
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Lancer Ollama localement (hors Docker) avec le modèle souhaité
ollama serve &
ollama pull llama3.2

# Démarrer l'API chatbot
uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
```

Puis accéder :

- `POST http://localhost:8002/api/chat`
- `ws://localhost:8002/ws/chat`
- `http://localhost:8002/docs` pour la documentation interactive.

## Utilisation avec Docker Compose

```bash
docker compose up -d ollama
docker exec -it ollama ollama pull llama3.2
docker compose up -d chatbot
```

Le service `chatbot` consomme automatiquement l’API Ollama exposée sur `http://ollama:11434`.

## Étapes suivantes

1. Enrichir le prompt et gérer la mémoire (context tokens) entre échanges avec Ollama.
2. Compléter `scripts/ingest_docs.py` pour générer un index RAG local.
3. Ajouter la STT/TTS locale et enrichir le front-end avec un composant chat dédié.
