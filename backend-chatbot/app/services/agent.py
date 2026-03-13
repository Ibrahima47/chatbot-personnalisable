"""Agent ReAct : le LLM décide quels outils utiliser et génère la réponse."""

from __future__ import annotations

import json
import re
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.config import get_settings
from app.core.logging import configure_logging
from app.services.llm import OllamaLLM
from app.services.profile import ChatbotProfile
from app.services.tools import AgentAction, ToolName, ToolRegistry, ToolResult

logger = configure_logging()

# ── Templates de prompts génériques ──────────────────────────────────────────
# Ces templates sont utilisés quand le profil ne fournit pas d'override.
# Placeholders agent : {name} {description} {tools} {schema_section}
#                      {history_section} {observations_section} {question}
# Placeholders synthèse : {name} {description} {language}
#                         {custom_instructions_section} {history_section}
#                         {observations} {question}

_DEFAULT_AGENT_PROMPT = """\
Tu es {name}, {description}.

Tu as accès à ces outils :
{tools}
{schema_section}
{history_section}
{observations_section}
Question de l'utilisateur : {question}

INSTRUCTIONS :
- Analyse la question et choisis L'OUTIL LE PLUS APPROPRIÉ.
- Pour les questions sur des données chiffrées (comptages, listes, budgets, statistiques, filtres) → utilise sql_query avec une requête SELECT valide.
- Pour les questions sur la documentation, les méthodologies, les guides, les définitions → utilise rag_search avec des mots-clés pertinents.
- Pour les salutations ou questions simples ne nécessitant pas de données → utilise answer.
- Si tu as déjà des résultats d'outils et qu'il te manque encore des informations, tu peux appeler un autre outil.

Réponds avec UN SEUL objet JSON valide, rien d'autre :
- SQL : {{"action": "sql_query", "query": "SELECT ..."}}
- Documentation : {{"action": "rag_search", "query": "mots-clés de recherche"}}
- Réponse directe : {{"action": "answer", "content": "ta réponse ici"}}

JSON :"""

_DEFAULT_SYNTHESIS_PROMPT = """\
Tu es {name}, {description}.
Réponds en {language} de manière claire et structurée.
{custom_instructions_section}
{history_section}
{observations_section}
Question de l'utilisateur : {question}

INSTRUCTIONS :
{answer_instructions}
- Utilise du markdown pour un affichage joli et structuré.
- Sois concis mais complet.
- Tiens compte de l'historique de conversation pour comprendre les références.
Réponse :"""


class ReActAgent:
    """Agent ReAct qui décide des outils à appeler et génère la réponse."""

    def __init__(
        self,
        llm: OllamaLLM,
        tool_registry: ToolRegistry,
        schema_context: str,
        profile: ChatbotProfile,
    ) -> None:
        self._llm = llm
        self._tools = tool_registry
        self._schema = schema_context
        self._profile = profile
        self._settings = get_settings()

    def update_schema(self, schema_context: str) -> None:
        """Met à jour le schéma DB (après rechargement)."""
        self._schema = schema_context

    async def run(
        self,
        question: str,
        *,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Exécute la boucle agent et streame les événements.

        Événements émis :
        - {"type": "status", "content": str}   — étapes intermédiaires
        - {"type": "token", "content": str}     — tokens de la réponse
        - {"type": "done", "metadata": dict, "sources": list}  — fin
        - {"type": "error", "message": str}     — erreur
        """
        history = history or []
        max_iter = self._settings.AGENT_MAX_ITERATIONS
        observations: List[ToolResult] = []
        metadata: Dict[str, Any] = {
            "history_turns": len(history) // 2,
            "agent_iterations": 0,
            "tools_used": [],
            "profile": self._profile.name,
        }
        sources: List[Dict[str, Any]] = []

        # ── Mode LLM pur : aucun outil enregistré → synthèse directe ─────────
        if not self._tools.has_tools():
            logger.info("[AGENT] Aucun outil actif — mode LLM direct.")
            yield {"type": "status", "content": "Génération de la réponse..."}
            synthesis_prompt = self._build_synthesis_prompt(question, history, [])
            try:
                async for chunk in self._llm.stream_generate(synthesis_prompt):
                    token = chunk.get("response") or ""
                    if token:
                        yield {"type": "token", "content": token}
                    if chunk.get("done", False):
                        metadata["llm"] = {
                            "model": self._llm._model,
                            "eval_count": chunk.get("eval_count"),
                            "total_duration": chunk.get("total_duration"),
                        }
                        break
            except Exception as exc:
                logger.exception("[AGENT] Erreur streaming LLM direct: %s", exc)
                yield {"type": "error", "message": str(exc)}
                return
            yield {"type": "done", "metadata": metadata, "sources": []}
            return

        yield {"type": "status", "content": "Analyse de la question..."}

        for iteration in range(max_iter):
            metadata["agent_iterations"] = iteration + 1

            # 1. Appel agent (non streamé) pour décider l'action
            agent_prompt = self._build_agent_prompt(question, history, observations)
            logger.debug(
                "[AGENT] ===== PROMPT AGENT (iter %s) =====\n%s",
                iteration + 1,
                agent_prompt[:500],
            )

            try:
                response = await self._llm.generate(agent_prompt)
                raw = (response.get("response") or "").strip()
                logger.debug("[AGENT] ===== RÉPONSE AGENT =====\n%s", raw)
            except Exception as exc:
                logger.error("[AGENT] Erreur appel LLM: %s", exc)
                yield {"type": "error", "message": f"Erreur LLM: {exc}"}
                return

            # 2. Parser l'action
            action = self._parse_action(raw)
            logger.info(
                "[AGENT] Action: %s | Input: %s",
                action.tool.value,
                action.input[:100],
            )

            # 3. Si réponse directe → streamer et terminer
            if action.tool == ToolName.ANSWER:
                metadata["tools_used"].append("answer")
                for word in action.input.split(" "):
                    yield {"type": "token", "content": word + " "}
                yield {"type": "done", "metadata": metadata, "sources": sources}
                return

            # 4. Exécuter l'outil
            tool_label = {
                ToolName.SQL_QUERY: "Interrogation de la base de données...",
                ToolName.RAG_SEARCH: "Recherche dans la documentation...",
            }
            yield {
                "type": "status",
                "content": tool_label.get(action.tool, "Traitement..."),
            }

            try:
                tool = self._tools.get(action.tool)
                result = await tool.execute(action.input)
                observations.append(result)
                metadata["tools_used"].append(action.tool.value)

                if result.data.get("sources"):
                    sources.extend(result.data["sources"])
                elif action.tool == ToolName.SQL_QUERY and result.success:
                    sources.append(
                        {
                            "type": "sql",
                            "query": result.data.get("sql", ""),
                            "row_count": result.data.get("row_count", 0),
                        }
                    )

                if action.tool == ToolName.SQL_QUERY:
                    metadata["sql"] = {
                        "success": result.success,
                        "sql": result.data.get("sql"),
                        "row_count": result.data.get("row_count", 0),
                        "error": result.data.get("error"),
                        "retries": result.data.get("retries", 0),
                    }
                elif action.tool == ToolName.RAG_SEARCH:
                    metadata["rag"] = {
                        "chunks_found": result.data.get("chunks_found", 0),
                        "top_similarity": result.data.get("top_similarity", 0),
                    }

            except KeyError:
                logger.error("[AGENT] Outil inconnu ou désactivé: %s", action.tool)
                yield {"type": "error", "message": f"Outil inconnu: {action.tool}"}
                return
            except Exception as exc:
                logger.error("[AGENT] Erreur exécution outil: %s", exc)
                observations.append(
                    ToolResult(
                        tool=action.tool,
                        success=False,
                        observation=f"Erreur: {exc}",
                    )
                )

            # 5. Si on a des résultats réussis → synthèse
            if any(o.success for o in observations):
                break

        # 6. Synthèse finale (streamée)
        yield {"type": "status", "content": "Génération de la réponse..."}

        synthesis_prompt = self._build_synthesis_prompt(question, history, observations)
        logger.debug(
            "[AGENT] ===== PROMPT SYNTHÈSE =====\n%s", synthesis_prompt[:500]
        )

        try:
            async for chunk in self._llm.stream_generate(synthesis_prompt):
                token = chunk.get("response") or ""
                if token:
                    yield {"type": "token", "content": token}
                if chunk.get("done", False):
                    metadata["llm"] = {
                        "model": self._llm._model,
                        "eval_count": chunk.get("eval_count"),
                        "total_duration": chunk.get("total_duration"),
                    }
                    break
        except Exception as exc:
            logger.exception("[AGENT] Erreur streaming synthèse: %s", exc)
            yield {"type": "error", "message": str(exc)}
            return

        yield {"type": "done", "metadata": metadata, "sources": sources}

    # ── Construction des prompts ───────────────────────────────────────────────

    def _build_agent_prompt(
        self,
        question: str,
        history: List[Dict[str, str]],
        observations: List[ToolResult],
    ) -> str:
        """Construit le prompt de décision agent depuis le profil."""
        template = self._profile.agent_prompt_override or _DEFAULT_AGENT_PROMPT

        # Section schéma (vide si SQL désactivé ou schema non chargé)
        schema_section = ""
        if self._schema:
            schema_section = f"SCHÉMA DE LA BASE DE DONNÉES POSTGRESQL :\n{self._schema}\n"

        # Section historique
        history_section = _format_history(history)

        # Section observations précédentes
        observations_section = ""
        if observations:
            obs_parts = ["RÉSULTATS DES OUTILS PRÉCÉDENTS :"]
            for obs in observations:
                obs_parts.append(f"[{obs.tool.value}] {'✓' if obs.success else '✗'}")
                obs_parts.append(obs.observation)
            observations_section = "\n".join(obs_parts) + "\n"

        return template.format(
            name=self._profile.name,
            description=self._profile.description,
            tools=self._tools.get_descriptions(),
            schema_section=schema_section,
            history_section=history_section,
            observations_section=observations_section,
            question=question,
        )

    def _build_synthesis_prompt(
        self,
        question: str,
        history: List[Dict[str, str]],
        observations: List[ToolResult],
    ) -> str:
        """Construit le prompt de synthèse depuis le profil."""
        template = self._profile.synthesis_prompt_override or _DEFAULT_SYNTHESIS_PROMPT

        history_section = _format_history(history)

        obs_parts = []
        for obs in observations:
            if obs.success:
                obs_parts.append(obs.observation)
            else:
                obs_parts.append(f"(Échec {obs.tool.value}: {obs.observation})")

        # Section observations + instructions adaptées selon le contexte
        if obs_parts:
            observations_section = "RÉSULTATS DES RECHERCHES :\n" + "\n\n".join(obs_parts)
            answer_instructions = (
                "- Base ta réponse sur les résultats fournis ci-dessus.\n"
                "- Si des données chiffrées sont disponibles, cite-les précisément.\n"
                "- Si les résultats sont insuffisants, indique-le honnêtement."
            )
        else:
            # Mode LLM pur : pas de résultats d'outils
            observations_section = ""
            answer_instructions = (
                "- Réponds directement avec tes connaissances générales.\n"
                "- Sois précis et honnête sur les limites de tes connaissances."
            )

        # Instructions métier personnalisées
        custom_instructions_section = ""
        if self._profile.custom_instructions:
            custom_instructions_section = (
                f"\nINSTRUCTIONS SPÉCIFIQUES :\n{self._profile.custom_instructions}\n"
            )

        return template.format(
            name=self._profile.name,
            description=self._profile.description,
            language=self._profile.language,
            custom_instructions_section=custom_instructions_section,
            history_section=history_section,
            observations_section=observations_section,
            answer_instructions=answer_instructions,
            question=question,
        )

    @staticmethod
    def _parse_action(raw: str) -> AgentAction:
        """Parse la réponse JSON de l'agent avec 4 niveaux de tolérance."""
        # Niveau 1 : JSON direct
        try:
            parsed = json.loads(raw)
            return _action_from_dict(parsed)
        except (json.JSONDecodeError, ValueError):
            pass

        # Niveau 2 : Extraction depuis bloc markdown
        json_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group(1).strip())
                return _action_from_dict(parsed)
            except (json.JSONDecodeError, ValueError):
                pass

        # Niveau 3 : Regex sur le pattern {"action": ...}
        action_match = re.search(r'\{\s*"action"\s*:\s*"(\w+)".*?\}', raw, re.DOTALL)
        if action_match:
            try:
                parsed = json.loads(action_match.group(0))
                return _action_from_dict(parsed)
            except (json.JSONDecodeError, ValueError):
                action_type = action_match.group(1)
                query_match = re.search(
                    r'"(?:query|content)"\s*:\s*"(.*?)"', raw, re.DOTALL
                )
                input_text = query_match.group(1) if query_match else ""
                try:
                    tool = ToolName(action_type)
                    return AgentAction(tool=tool, input=input_text)
                except ValueError:
                    pass

        # Niveau 4 : Fallback — traiter comme réponse directe
        logger.warning("[AGENT] Parsing JSON échoué, fallback answer: %s", raw[:100])
        return AgentAction(tool=ToolName.ANSWER, input=raw)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _action_from_dict(data: Dict[str, Any]) -> AgentAction:
    """Convertit un dict parsé en AgentAction."""
    action_str = data.get("action", "").lower()
    tool = ToolName(action_str)
    if tool == ToolName.ANSWER:
        return AgentAction(tool=tool, input=data.get("content", ""))
    return AgentAction(tool=tool, input=data.get("query", ""))


def _format_history(history: List[Dict[str, str]]) -> str:
    """Formate l'historique pour injection dans les prompts."""
    if not history:
        return ""
    lines = ["HISTORIQUE DE LA CONVERSATION :"]
    for entry in history:
        role = entry.get("role", "")
        content = entry.get("content", "")
        if len(content) > 300:
            content = content[:300] + "..."
        label = "Utilisateur" if role == "user" else "Assistant"
        lines.append(f"{label} : {content}")
    lines.append("")
    return "\n".join(lines)
