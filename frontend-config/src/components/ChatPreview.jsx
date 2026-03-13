import { useState } from 'react'

// En dev (port 3010), le Vite proxy ne couvre pas /ui → on pointe directement vers le backend hôte
// En Docker (nginx), /ui est proxifié vers chatbot:8002
const CHATBOT_UI_URL =
  typeof window !== 'undefined' && window.location.port === '3010'
    ? 'http://localhost:8010/ui'
    : '/ui'

export default function ChatPreview({ selectedId, isDirty, onSave, onActivate }) {
  const [iframeKey, setIframeKey] = useState(0)

  const refresh = () => setIframeKey(k => k + 1)

  return (
    <div className="preview-area">
      <div className="preview-header">
        <span>Aperçu du chatbot</span>
        <div className="preview-header-actions">
          <button className="preview-icon-btn" onClick={refresh} title="Rafraîchir l'aperçu">↻</button>
          <a
            className="preview-icon-btn"
            href={CHATBOT_UI_URL}
            target="_blank"
            rel="noopener noreferrer"
            title="Ouvrir le chatbot dans un nouvel onglet"
          >
            ↗
          </a>
        </div>
      </div>

      <div className="preview-frame">
        <iframe
          key={iframeKey}
          src={CHATBOT_UI_URL}
          title="Aperçu chatbot"
          sandbox="allow-scripts allow-same-origin allow-forms"
        />
      </div>

      <p className="preview-note">
        L&apos;aperçu reflète le profil <strong>actif</strong>.
        Sauvegardez + activez pour voir les changements.
      </p>

      <div className="preview-actions">
        <button
          className="btn-save"
          onClick={onSave}
          disabled={!selectedId || !isDirty}
          title={!isDirty ? 'Aucune modification à sauvegarder' : 'Sauvegarder les modifications'}
        >
          Sauvegarder
        </button>
        <button
          className="btn-activate"
          onClick={onActivate}
          disabled={!selectedId}
          title="Activer ce profil"
        >
          Activer
        </button>
      </div>
    </div>
  )
}
