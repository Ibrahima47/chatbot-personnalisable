export default function ProfileEditor({ profileId, formData, ollamaModels, onChange }) {
  const llm = formData.llm || {}
  const tools = formData.tools || {}
  const sql = tools.sql || {}
  const rag = tools.rag || {}
  const ui = formData.ui || {}

  const isPureLLM = !sql.enabled && !rag.enabled

  return (
    <div className="profile-editor">

      {/* ── Identité ── */}
      <details className="section-card" open>
        <summary>Identité du chatbot</summary>
        <div className="section-body">
          <div className="field">
            <label>Comment s&apos;appelle votre assistant ?</label>
            <input
              type="text"
              value={formData.name || ''}
              onChange={e => onChange(['name'], e.target.value)}
              placeholder="Ex: Leral Assistant"
            />
          </div>
          <div className="field">
            <label>Description courte</label>
            <input
              type="text"
              value={formData.description || ''}
              onChange={e => onChange(['description'], e.target.value)}
              placeholder="Ex: assistant RH pour les mines"
            />
          </div>
          <div className="fields-row">
            <div className="field">
              <label>Langue de réponse</label>
              <select value={formData.language || 'fr'} onChange={e => onChange(['language'], e.target.value)}>
                <option value="fr">Français</option>
                <option value="en">English</option>
                <option value="ar">العربية</option>
                <option value="wo">Wolof</option>
              </select>
            </div>
          </div>
          <div className="field">
            <label>Instructions métier (personnalité, contexte, règles)</label>
            <textarea
              value={formData.custom_instructions || ''}
              onChange={e => onChange(['custom_instructions'], e.target.value)}
              placeholder="Ex: Tu es un expert en mines sénégalaises. Réponds toujours en citant tes sources..."
            />
            <span className="field-hint">Ces instructions sont injectées dans chaque prompt. Plus c&apos;est précis, meilleure est la qualité.</span>
          </div>
        </div>
      </details>

      {/* ── Modèle IA ── */}
      <details className="section-card" open>
        <summary>Modèle IA</summary>
        <div className="section-body">
          <div className="field">
            <label>Modèle de génération</label>
            {ollamaModels.length > 0 ? (
              <select value={llm.model || ''} onChange={e => onChange(['llm', 'model'], e.target.value)}>
                {ollamaModels.map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            ) : (
              <input
                type="text"
                value={llm.model || ''}
                onChange={e => onChange(['llm', 'model'], e.target.value)}
                placeholder="Ex: llama3.1:8b"
              />
            )}
            <span className="field-hint">Modèle Ollama pour générer les réponses.</span>
          </div>
          <div className="field">
            <label>Modèle d&apos;embeddings</label>
            <input
              type="text"
              value={llm.embed_model || ''}
              onChange={e => onChange(['llm', 'embed_model'], e.target.value)}
              placeholder="Ex: nomic-embed-text"
            />
            <span className="field-hint">Utilisé pour la recherche sémantique (RAG).</span>
          </div>
          <div className="fields-row">
            <div className="field">
              <label>Tokens max par réponse</label>
              <input
                type="number"
                min={256}
                max={32768}
                step={256}
                value={llm.max_tokens || 4096}
                onChange={e => onChange(['llm', 'max_tokens'], parseInt(e.target.value))}
              />
            </div>
          </div>
          <div className="field">
            <label>Température — Strict ↔ Créatif</label>
            <div className="slider-row">
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={llm.temperature ?? 0.2}
                onChange={e => onChange(['llm', 'temperature'], parseFloat(e.target.value))}
              />
              <span className="slider-value">{(llm.temperature ?? 0.2).toFixed(2)}</span>
            </div>
            <div className="slider-labels"><span>Strict (0)</span><span>Créatif (1)</span></div>
          </div>
        </div>
      </details>

      {/* ── Outils ── */}
      <details className="section-card" open>
        <summary>Outils activés</summary>
        <div className="section-body">
          {isPureLLM && (
            <div className="mode-badge">
              ✦ Mode LLM pur — Le chatbot répond uniquement avec ses connaissances internes (pas d&apos;accès SQL ni documents).
            </div>
          )}

          <div className="toggle-row">
            <span>Accès base de données SQL</span>
            <label className="toggle">
              <input type="checkbox" checked={!!sql.enabled} onChange={e => onChange(['tools', 'sql', 'enabled'], e.target.checked)} />
              <span className="toggle-slider" />
            </label>
          </div>
          {sql.enabled && (
            <div className="fields-row">
              <div className="field">
                <label>Lignes max par requête</label>
                <input type="number" min={1} max={500} value={sql.max_rows || 50} onChange={e => onChange(['tools', 'sql', 'max_rows'], parseInt(e.target.value))} />
              </div>
              <div className="field">
                <label>Timeout requête (s)</label>
                <input type="number" min={1} max={120} step={0.5} value={sql.query_timeout || 10} onChange={e => onChange(['tools', 'sql', 'query_timeout'], parseFloat(e.target.value))} />
              </div>
            </div>
          )}

          <div className="toggle-row">
            <span>Recherche dans les documents (RAG)</span>
            <label className="toggle">
              <input type="checkbox" checked={!!rag.enabled} onChange={e => onChange(['tools', 'rag', 'enabled'], e.target.checked)} />
              <span className="toggle-slider" />
            </label>
          </div>
          {rag.enabled && (
            <div className="fields-row">
              <div className="field">
                <label>Passages retournés (top-k)</label>
                <input type="number" min={1} max={20} value={rag.top_k || 5} onChange={e => onChange(['tools', 'rag', 'top_k'], parseInt(e.target.value))} />
              </div>
              <div className="field">
                <label>Taille des chunks</label>
                <input type="number" min={100} max={2000} step={50} value={rag.chunk_size || 500} onChange={e => onChange(['tools', 'rag', 'chunk_size'], parseInt(e.target.value))} />
              </div>
            </div>
          )}
        </div>
      </details>

      {/* ── Interface ── */}
      <details className="section-card" open>
        <summary>Interface utilisateur</summary>
        <div className="section-body">
          <div className="field">
            <label>Titre affiché dans le chatbot</label>
            <input type="text" value={ui.title || ''} onChange={e => onChange(['ui', 'title'], e.target.value)} placeholder="Ex: Assistant Mines" />
          </div>
          <div className="field">
            <label>Sous-titre</label>
            <input type="text" value={ui.subtitle || ''} onChange={e => onChange(['ui', 'subtitle'], e.target.value)} placeholder="Ex: Propulsé par IA" />
          </div>
          <div className="field">
            <label>Couleur principale</label>
            <div className="color-row">
              <input type="color" value={ui.primary_color || '#14b8a6'} onChange={e => onChange(['ui', 'primary_color'], e.target.value)} />
              <input type="text" value={ui.primary_color || '#14b8a6'} onChange={e => onChange(['ui', 'primary_color'], e.target.value)} placeholder="#14b8a6" />
            </div>
          </div>
          <div className="field">
            <label>Texte de l&apos;invite (placeholder)</label>
            <input type="text" value={ui.placeholder || ''} onChange={e => onChange(['ui', 'placeholder'], e.target.value)} placeholder="Ex: Posez votre question..." />
          </div>
          <div className="field">
            <label>Message de bienvenue</label>
            <input type="text" value={ui.welcome_message || ''} onChange={e => onChange(['ui', 'welcome_message'], e.target.value)} placeholder="Ex: Bonjour ! Comment puis-je vous aider ?" />
            <span className="field-hint">Laissez vide pour ne pas afficher de message initial.</span>
          </div>
        </div>
      </details>

      {/* ── Avancé ── */}
      <details className="section-card">
        <summary>Avancé — Overrides de prompts</summary>
        <div className="section-body">
          <div className="field">
            <label>Override prompt de l&apos;agent</label>
            <textarea
              value={formData.agent_prompt_override || ''}
              onChange={e => onChange(['agent_prompt_override'], e.target.value)}
              placeholder="Laissez vide pour utiliser le prompt par défaut. Placeholders disponibles : {name} {description} {tools} {schema_section} {history_section} {observations_section} {question}"
            />
            <span className="field-hint">Remplace entièrement le prompt de l&apos;agent ReAct. Réservé aux utilisateurs avancés.</span>
          </div>
          <div className="field">
            <label>Override prompt de synthèse</label>
            <textarea
              value={formData.synthesis_prompt_override || ''}
              onChange={e => onChange(['synthesis_prompt_override'], e.target.value)}
              placeholder="Laissez vide pour utiliser le prompt par défaut. Placeholders : {name} {description} {language} {custom_instructions_section} {history_section} {observations_section} {answer_instructions} {question}"
            />
          </div>
        </div>
      </details>

    </div>
  )
}
