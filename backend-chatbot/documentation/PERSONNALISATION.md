# Guide de personnalisation du chatbot

Ce document explique **pas à pas** comment configurer et personnaliser ce service
chatbot pour un nouveau projet, même si tu n'as jamais touché au code.

---

## Table des matières

1. [Comment ça marche en deux mots](#1-comment-ça-marche-en-deux-mots)
2. [Structure des fichiers importants](#2-structure-des-fichiers-importants)
3. [Créer un nouveau profil YAML](#3-créer-un-nouveau-profil-yaml)
4. [Référence complète du profil YAML](#4-référence-complète-du-profil-yaml)
5. [Activer un profil](#5-activer-un-profil)
6. [Choisir son modèle LLM](#6-choisir-son-modèle-llm)
7. [Activer / désactiver les outils](#7-activer--désactiver-les-outils)
8. [Personnaliser le comportement de l'assistant](#8-personnaliser-le-comportement-de-lassistant)
9. [Personnaliser l'interface web](#9-personnaliser-linterface-web)
10. [Surcharger les valeurs via variables d'environnement](#10-surcharger-les-valeurs-via-variables-denvironnement)
11. [Cas d'usage concrets](#11-cas-dusage-concrets)
12. [FAQ et erreurs fréquentes](#12-faq-et-erreurs-fréquentes)

---

## 1. Comment ça marche en deux mots

Le chatbot est **entièrement piloté par un fichier YAML** appelé **profil**.
Un profil définit :

- Le **nom** et la **personnalité** de l'assistant
- Le **modèle IA** à utiliser (llama3.1, mistral, etc.)
- Les **outils activés** (interrogation SQL, recherche documentaire RAG, ou les deux)
- L'**apparence** de l'interface web embarquée

Pour changer de projet, il suffit de créer un nouveau fichier `.yaml` dans le
dossier `profiles/` et de pointer dessus via une variable d'environnement.
**Aucune modification du code n'est nécessaire.**

### Schéma de fonctionnement

```
.env
  └─ CHATBOT_PROFILE=mon_projet
            │
            ▼
  profiles/mon_projet.yaml   ←── ta config
            │  (fusionne sur)
  profiles/default.yaml      ←── valeurs de base
            │
            ▼
  Orchestrateur au démarrage
    ├─ Charge le bon modèle LLM
    ├─ Active les outils configurés
    └─ Injecte la personnalité dans les prompts
```

---

## 2. Structure des fichiers importants

```
backend-chatbot/
├── profiles/                  ← DOSSIER CLÉ : tes profils de personnalisation
│   ├── default.yaml           ← valeurs par défaut (ne pas supprimer)
│   ├── seninfra.yaml          ← profil projet SENInfra
│   ├── quizz_model.yaml       ← profil projet Quiz
│   └── leralmine.yaml         ← profil projet LeralMine
│
├── .env.example               ← modèle de configuration (copier vers .env)
├── .env                       ← ta configuration locale (NE PAS committer)
│
└── app/
    ├── config.py              ← lit le .env
    └── services/
        └── profile.py         ← moteur qui charge les YAML
```

> **Règle d'or :** tu n'as presque jamais besoin de modifier les fichiers
> dans `app/`. Tout se passe dans `profiles/` et `.env`.

---

## 3. Créer un nouveau profil YAML

### Étape 1 — Copier le profil default comme point de départ

```bash
cp profiles/default.yaml profiles/mon_projet.yaml
```

### Étape 2 — Éditer le fichier

Ouvre `profiles/mon_projet.yaml` dans ton éditeur et modifie les valeurs.
Seule la section que tu modifies a besoin d'être présente : les valeurs
manquantes sont automatiquement héritées de `default.yaml`.

Exemple minimal (juste le nom et le modèle) :

```yaml
name: "Mon Assistant"
description: "assistant spécialisé dans la comptabilité"
language: "fr"

llm:
  model: "mistral:7b"
```

### Étape 3 — Activer le profil dans `.env`

```env
CHATBOT_PROFILE=mon_projet
```

### Étape 4 — Redémarrer le service

```bash
docker-compose restart chatbot
# ou en développement local :
uvicorn app.main:app --reload --port 8002
```

---

## 4. Référence complète du profil YAML

Voici tous les paramètres disponibles, avec leur valeur par défaut et leur explication.

```yaml
# ── Identité de l'assistant ──────────────────────────────────────────────────

# Nom affiché dans l'interface et injecté dans les prompts
name: "Assistant"

# Description courte du domaine d'expertise, injectée dans les prompts
# Ex: "expert en droit fiscal français", "assistant RH pour les PME"
description: "assistant généraliste"

# Langue de réponse de l'assistant
# Valeurs courantes : "fr", "en", "ar", "wo" (wolof)
language: "fr"

# Instructions métier supplémentaires injectées dans le prompt de synthèse.
# C'est ici que tu définis les règles de comportement spécifiques à ton projet.
# Laisser vide pour un comportement générique.
custom_instructions: ""


# ── Configuration du modèle LLM ──────────────────────────────────────────────
llm:
  # Modèle Ollama pour le chat (doit être préalablement téléchargé)
  # Modèles disponibles courants : llama3.1:8b | mistral:7b | llama3.2:latest
  #                                 phi3:mini | gemma2:9b | qwen2:7b
  model: "llama3.1:8b"

  # Modèle Ollama pour les embeddings (recherche documentaire RAG)
  # À ne changer que si tu sais ce que tu fais (768 dims requis par défaut)
  embed_model: "nomic-embed-text"

  # Nombre maximum de tokens générés par réponse
  # Augmenter pour des réponses plus longues, diminuer pour aller plus vite
  max_tokens: 4096

  # Créativité du modèle : 0.0 = déterministe/factuel, 1.0 = très créatif
  # Recommandé : 0.1-0.2 pour données/analyses, 0.4-0.7 pour contenu créatif
  temperature: 0.2


# ── Configuration des outils ─────────────────────────────────────────────────
tools:

  # Outil SQL : interroge une base de données PostgreSQL
  sql:
    # Mettre à false si ton projet n'a pas de base de données
    enabled: true
    # Nombre maximum de lignes retournées par requête
    max_rows: 50
    # Timeout en secondes pour chaque requête SQL
    query_timeout: 10.0

  # Outil RAG : recherche dans des documents indexés (PDF, textes, etc.)
  rag:
    # Mettre à false si ton projet n'a pas de documentation à indexer
    enabled: true
    # Nombre de passages documentaires retournés par recherche
    # Augmenter si les réponses manquent de contexte
    top_k: 5
    # Taille d'un passage documentaire en caractères (lors de l'ingestion)
    chunk_size: 500
    # Chevauchement entre passages consécutifs (améliore la cohérence)
    chunk_overlap: 50


# ── Interface web embarquée (/ui) ────────────────────────────────────────────
ui:
  # Titre affiché en haut de l'interface
  title: "Chatbot Assistant"

  # Sous-titre (ex: nom de la technologie, version, contexte)
  subtitle: "Propulsé par Ollama"

  # Couleur principale (bouton, bulles utilisateur) au format hexadécimal CSS
  # Exemples : "#14b8a6" (vert-bleu) | "#6366f1" (violet) | "#f59e0b" (ambre)
  #            "#ef4444" (rouge)      | "#3b82f6" (bleu)   | "#10b981" (vert)
  primary_color: "#14b8a6"

  # Texte affiché dans la zone de saisie quand elle est vide
  placeholder: "Écris ta question..."

  # Message automatique affiché à l'ouverture du chat (laisser vide pour rien)
  welcome_message: ""
```

---

## 5. Activer un profil

### Via le fichier `.env` (recommandé)

```env
CHATBOT_PROFILE=seninfra
```

### Via Docker Compose

Dans ton `docker-compose.yml` :

```yaml
services:
  chatbot:
    environment:
      - CHATBOT_PROFILE=quizz_model
```

### Via la ligne de commande (développement)

```bash
CHATBOT_PROFILE=leralmine uvicorn app.main:app --reload --port 8002
```

---

## 6. Choisir son modèle LLM

### Modèles disponibles dans Ollama

Pour voir les modèles installés sur ton serveur Ollama :

```bash
# Si Ollama tourne en local
ollama list

# Si Ollama tourne dans Docker
docker exec <nom_conteneur_ollama> ollama list
```

### Télécharger un nouveau modèle

```bash
# En local
ollama pull mistral:7b

# Dans Docker
docker exec <nom_conteneur_ollama> ollama pull mistral:7b
```

### Comparatif des modèles courants

| Modèle | RAM requise | Vitesse | Qualité | Usage recommandé |
|---|---|---|---|---|
| `llama3.2:latest` | ~4 Go | Rapide | Bonne | Usage général, tests |
| `llama3.1:8b` | ~6 Go | Moyen | Très bonne | Production, données |
| `mistral:7b` | ~5 Go | Rapide | Très bonne | Texte, génération |
| `phi3:mini` | ~2 Go | Très rapide | Correcte | Ressources limitées |
| `gemma2:9b` | ~7 Go | Moyen | Excellente | Raisonnement |
| `qwen2:7b` | ~5 Go | Rapide | Très bonne | Multilingue |

### Définir le modèle dans le profil YAML

```yaml
llm:
  model: "mistral:7b"
```

### Forcer un modèle via `.env` (surcharge le profil)

```env
OLLAMA_MODEL=phi3:mini
```

> Utile pour tester rapidement un autre modèle sans modifier le profil.

---

## 7. Activer / désactiver les outils

Le chatbot dispose de deux outils que l'agent peut utiliser :

| Outil | Clé YAML | Description |
|---|---|---|
| **SQL** | `tools.sql.enabled` | Interroge une base PostgreSQL pour répondre avec des données chiffrées |
| **RAG** | `tools.rag.enabled` | Cherche dans des documents indexés pour répondre sur la documentation |

### Projet sans base de données (documentation uniquement)

```yaml
tools:
  sql:
    enabled: false    # ← désactivé
  rag:
    enabled: true
    top_k: 8          # plus de passages pour plus de contexte
```

### Projet sans documentation (base de données uniquement)

```yaml
tools:
  sql:
    enabled: true
  rag:
    enabled: false    # ← désactivé
```

### Chatbot conversationnel simple (aucun outil — mode LLM pur)

```yaml
tools:
  sql:
    enabled: false
  rag:
    enabled: false
```

> Dans ce cas, l'agent bypasse entièrement la boucle ReAct et répond
> directement depuis les connaissances du modèle LLM. C'est le mode le
> plus léger : pas de connexion DB, pas de pgvector, juste Ollama.

---

## 8. Personnaliser le comportement de l'assistant

### Le champ `custom_instructions`

C'est **le champ le plus important** pour définir la personnalité et les règles
métier de ton assistant. Son contenu est injecté dans chaque réponse générée.

#### Bonnes pratiques

- Décris **ce que l'assistant peut faire** et **ce qu'il ne doit pas faire**
- Précise les **restrictions de domaine** si l'assistant doit rester dans un périmètre
- Indique le **style de réponse** souhaité (formel, pédagogue, concis, etc.)
- Utilise des règles claires et explicites

#### Exemples par type de projet

**Assistant support client e-commerce :**
```yaml
custom_instructions: |
  Tu es un agent de support client pour une boutique en ligne de vêtements.
  Tu réponds uniquement aux questions sur les commandes, livraisons, retours et produits.
  Pour toute question hors périmètre, oriente l'utilisateur vers support@boutique.com.
  Reste toujours poli, empathique et propose des solutions concrètes.
  Si tu ne connais pas la réponse, admets-le et propose d'escalader au support humain.
```

**Assistant juridique interne :**
```yaml
custom_instructions: |
  Tu es un assistant juridique interne spécialisé en droit du travail sénégalais.
  IMPORTANT : tes réponses ne constituent pas un avis juridique officiel.
  Cite toujours les articles de loi ou textes réglementaires pertinents.
  Pour les cas complexes, recommande de consulter un juriste.
  Réponds uniquement en français, de manière structurée et précise.
```

**Assistant pédagogique :**
```yaml
custom_instructions: |
  Tu es un tuteur pédagogue bienveillant et encourageant.
  Adapte tes explications au niveau apparent de l'utilisateur.
  Utilise des analogies et des exemples concrets.
  Ne donne jamais directement les réponses aux exercices : guide l'apprenant
  avec des questions et des indices pour qu'il trouve par lui-même.
```

### Overrides de prompts complets (cas avancé)

Si `custom_instructions` ne suffit pas et que tu veux **réécrire entièrement**
le comportement de l'agent, tu peux utiliser les overrides de prompts.

> ⚠️ **Attention** : c'est une fonctionnalité avancée. Un prompt mal formé
> peut rendre l'agent non fonctionnel. Maîtrise bien les placeholders avant
> de l'utiliser.

**Placeholders disponibles dans `agent_prompt_override` :**

| Placeholder | Contenu |
|---|---|
| `{name}` | Nom de l'assistant (depuis `name`) |
| `{description}` | Description (depuis `description`) |
| `{tools}` | Liste des outils disponibles (générée automatiquement) |
| `{schema_section}` | Schéma de la base de données (vide si SQL désactivé) |
| `{history_section}` | Historique de la conversation |
| `{observations_section}` | Résultats des outils précédents |
| `{question}` | Question actuelle de l'utilisateur |

**Placeholders disponibles dans `synthesis_prompt_override` :**

| Placeholder | Contenu |
|---|---|
| `{name}` | Nom de l'assistant |
| `{description}` | Description |
| `{language}` | Langue de réponse |
| `{custom_instructions_section}` | Tes instructions métier |
| `{history_section}` | Historique de la conversation |
| `{observations_section}` | Résultats des outils (SQL ou RAG), vide si aucun outil |
| `{answer_instructions}` | Instructions auto-adaptées (données vs LLM pur) |
| `{question}` | Question actuelle |

Exemple d'usage :

```yaml
synthesis_prompt_override: |
  Tu t'appelles {name} et tu es {description}.
  Réponds TOUJOURS en {language} avec des bullet points.
  {custom_instructions_section}
  {history_section}
  Données disponibles :
  {observations}
  Question : {question}
  Réponse structurée :
```

---

## 9. Personnaliser l'interface web

L'interface est accessible à l'URL **`http://localhost:8002/ui`**.
Elle est générée automatiquement depuis la section `ui` du profil.

```yaml
ui:
  title: "Mon Chatbot"           # Titre dans l'onglet et en haut de la page
  subtitle: "IA locale sécurisée" # Sous-titre gris sous le titre
  primary_color: "#6366f1"       # Couleur des boutons et bulles utilisateur
  placeholder: "Votre question..." # Texte placeholder dans la zone de saisie
  welcome_message: "Bonjour !"   # Message automatique à l'ouverture
```

### Palette de couleurs suggérées

```
Vert-bleu  (défaut) : #14b8a6
Bleu                : #3b82f6
Violet              : #6366f1
Rose                : #ec4899
Rouge               : #ef4444
Orange              : #f97316
Ambre               : #f59e0b
Vert                : #22c55e
Gris ardoise        : #64748b
```

---

## 10. Surcharger les valeurs via variables d'environnement

Les variables d'environnement (dans `.env` ou Docker) ont **toujours priorité**
sur les valeurs du profil YAML. Utile pour les déploiements multi-environnements.

| Variable d'env | Profil YAML équivalent | Effet |
|---|---|---|
| `CHATBOT_PROFILE` | — | Nom du profil à charger |
| `OLLAMA_MODEL` | `llm.model` | Modèle de chat |
| `OLLAMA_EMBED_MODEL` | `llm.embed_model` | Modèle d'embeddings |
| `OLLAMA_MAX_TOKENS` | `llm.max_tokens` | Tokens max par réponse |
| `OLLAMA_TEMPERATURE` | `llm.temperature` | Température |
| `OLLAMA_BASE_URL` | — | URL du serveur Ollama |
| `DATABASE_URL` | — | Connexion PostgreSQL |

### Exemple : profil seninfra mais avec un modèle plus léger en dev

```env
# .env (développement)
CHATBOT_PROFILE=seninfra
OLLAMA_MODEL=llama3.2:latest    # plus léger pour les tests
```

```env
# .env (production)
CHATBOT_PROFILE=seninfra
# OLLAMA_MODEL non défini → utilise llama3.1:8b du profil YAML
```

---

## 11. Cas d'usage concrets

### Cas 1 : Ajouter le chatbot au projet PouleConnect

```bash
# 1. Créer le profil
cp profiles/default.yaml profiles/pouleconnect.yaml
```

```yaml
# profiles/pouleconnect.yaml
name: "Poulet Assistant"
description: "assistant de la marketplace avicole PouleConnect"
language: "fr"

custom_instructions: |
  Tu aides les éleveurs et acheteurs sur la plateforme PouleConnect.
  Tu réponds aux questions sur les commandes, les prix des volailles,
  les éleveurs disponibles et les conseils d'élevage.
  Pour les questions vétérinaires, recommande de consulter un professionnel.

llm:
  model: "llama3.1:8b"
  temperature: 0.3

tools:
  sql:
    enabled: true     # accès aux données commandes/éleveurs
    max_rows: 30
  rag:
    enabled: true     # accès aux guides d'élevage
    top_k: 4

ui:
  title: "PouleConnect Assistant"
  subtitle: "Votre conseiller avicole"
  primary_color: "#f59e0b"
  placeholder: "Posez votre question sur PouleConnect..."
  welcome_message: "Bonjour ! Comment puis-je vous aider aujourd'hui ?"
```

```env
# .env
CHATBOT_PROFILE=pouleconnect
DATABASE_URL=postgresql://poule_user:poule_pass@postgres:5432/pouleconnect_db
```

---

### Cas 2 : Chatbot de documentation technique (sans SQL)

```yaml
# profiles/doc_tech.yaml
name: "DocBot"
description: "assistant de documentation technique"
language: "fr"

custom_instructions: |
  Tu aides les développeurs à naviguer dans la documentation technique.
  Sois précis, cite toujours la source documentaire.
  Pour les questions de code, formate les exemples dans des blocs ```code```.

llm:
  model: "mistral:7b"
  temperature: 0.1    # très déterministe pour la doc technique

tools:
  sql:
    enabled: false    # pas de base de données
  rag:
    enabled: true
    top_k: 6
    chunk_size: 400   # passages plus courts pour la doc technique

ui:
  title: "Documentation Assistant"
  primary_color: "#3b82f6"
  welcome_message: "Bonjour ! Cherchez dans la documentation :"
```

---

### Cas 3 : Chatbot multilingue (wolof/français)

```yaml
# profiles/bilingual.yaml
name: "Këlël Assistant"
description: "assistant bilingue français-wolof"
language: "fr"

custom_instructions: |
  Tu réponds dans la langue dans laquelle l'utilisateur t'écrit.
  Si l'utilisateur écrit en wolof, réponds en wolof.
  Si l'utilisateur écrit en français, réponds en français.
  Tu peux mélanger les langues si l'utilisateur le fait.

llm:
  model: "llama3.1:8b"
  temperature: 0.3
```

---

## 12. FAQ et erreurs fréquentes

### ❓ Le chatbot démarre mais répond comme le profil `default` alors que j'ai changé le profil

**Vérifier :**
1. Le fichier `.env` contient bien `CHATBOT_PROFILE=mon_profil`
2. Le fichier `profiles/mon_profil.yaml` existe
3. Le service a bien été **redémarré** après la modification

```bash
# Vérifier que le profil est bien chargé (regarder les logs au démarrage)
docker-compose logs chatbot | grep "Profil"
```

---

### ❓ Erreur `Profil 'xxx' introuvable` dans les logs

Le fichier `profiles/xxx.yaml` n'existe pas. Crée-le ou vérifie l'orthographe
dans `CHATBOT_PROFILE`.

---

### ❓ Le modèle ne répond pas / timeout

1. Vérifier qu'Ollama est démarré : `curl http://localhost:11434/api/tags`
2. Vérifier que le modèle est téléchargé : `ollama list`
3. Si le modèle n'est pas dans la liste : `ollama pull nom_du_modele`

---

### ❓ L'outil SQL retourne une erreur de connexion

Vérifier la variable `DATABASE_URL` dans `.env` :

```env
DATABASE_URL=postgresql://USER:MOT_DE_PASSE@HOST:PORT/NOM_BASE
```

S'assurer que la base PostgreSQL est démarrée et accessible depuis le
conteneur chatbot.

---

### ❓ La recherche RAG ne trouve rien

Les documents doivent être **ingérés** avant d'être disponibles.
Lancer le script d'ingestion :

```bash
# Placer tes fichiers dans rag-data/pending/
# Puis lancer l'ingestion :
docker exec <conteneur_chatbot> python scripts/ingest_docs.py
```

---

### ❓ Comment voir les profils disponibles et lequel est actif ?

L'endpoint `/health` retourne le profil actif :

```bash
curl http://localhost:8002/health
```

Réponse :
```json
{
  "status": "healthy",
  "profile": "seninfra",
  "chatbot_name": "SENInfra Assistant",
  "llm": { "model": "llama3.1:8b", ... }
}
```

---

### ❓ Comment tester l'interface rapidement ?

Ouvre dans ton navigateur : **`http://localhost:8002/ui`**

Ou tester via l'API directement :

```bash
curl -X POST http://localhost:8002/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Bonjour, qui es-tu ?"}'
```

---

*Document généré pour le projet chatbot-personnalisable — backend-chatbot v0.1.0*
