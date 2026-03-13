import { useState, useEffect, useCallback, useRef } from 'react'
import Sidebar from './components/Sidebar.jsx'
import ProfileEditor from './components/ProfileEditor.jsx'
import ChatPreview from './components/ChatPreview.jsx'
import NewProfileModal from './components/NewProfileModal.jsx'

const DEFAULT_FORM = {
  name: '',
  description: '',
  language: 'fr',
  custom_instructions: '',
  llm: { model: 'llama3.1:8b', embed_model: 'nomic-embed-text', max_tokens: 4096, temperature: 0.2 },
  tools: {
    sql: { enabled: true, max_rows: 50, query_timeout: 10.0 },
    rag: { enabled: true, top_k: 5, chunk_size: 500, chunk_overlap: 50 },
  },
  ui: {
    title: 'Chatbot Assistant',
    subtitle: 'Propulsé par Ollama',
    primary_color: '#14b8a6',
    placeholder: 'Écris ta question...',
    welcome_message: '',
  },
  agent_prompt_override: '',
  synthesis_prompt_override: '',
}

function deepClone(obj) {
  return JSON.parse(JSON.stringify(obj))
}

function setNestedValue(obj, path, value) {
  const clone = deepClone(obj)
  let current = clone
  for (let i = 0; i < path.length - 1; i++) {
    current = current[path[i]]
  }
  current[path[path.length - 1]] = value
  return clone
}

export default function App() {
  const [profiles, setProfiles] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [formData, setFormData] = useState(deepClone(DEFAULT_FORM))
  const [savedData, setSavedData] = useState(null)
  const [isDirty, setIsDirty] = useState(false)
  const [ollamaModels, setOllamaModels] = useState([])
  const [message, setMessage] = useState(null)
  const [showModal, setShowModal] = useState(false)
  const [previewWidth, setPreviewWidth] = useState(420)
  const isResizing = useRef(false)
  const startX = useRef(0)
  const startWidth = useRef(0)

  const handleResizeStart = useCallback((e) => {
    isResizing.current = true
    startX.current = e.clientX
    startWidth.current = previewWidth
    e.preventDefault()
  }, [previewWidth])

  useEffect(() => {
    const handleResizeMove = (e) => {
      if (!isResizing.current) return
      const delta = startX.current - e.clientX
      const newWidth = Math.max(280, Math.min(700, startWidth.current + delta))
      setPreviewWidth(newWidth)
    }
    const handleResizeEnd = () => {
      isResizing.current = false
    }
    document.addEventListener('mousemove', handleResizeMove)
    document.addEventListener('mouseup', handleResizeEnd)
    return () => {
      document.removeEventListener('mousemove', handleResizeMove)
      document.removeEventListener('mouseup', handleResizeEnd)
    }
  }, [])

  const showMsg = useCallback((type, text) => {
    setMessage({ type, text })
    setTimeout(() => setMessage(null), 4000)
  }, [])

  const loadProfiles = useCallback(async () => {
    try {
      const res = await fetch('/api/config/profiles')
      if (!res.ok) throw new Error('Erreur chargement profils')
      const data = await res.json()
      setProfiles(data)
    } catch {
      showMsg('error', 'Impossible de charger les profils.')
    }
  }, [showMsg])

  const loadOllamaModels = useCallback(async () => {
    try {
      const res = await fetch('/api/config/ollama/models')
      if (res.ok) {
        const data = await res.json()
        setOllamaModels(data.models || [])
      }
    } catch {
      // Ollama peut être hors ligne, pas bloquant
    }
  }, [])

  useEffect(() => {
    loadProfiles()
    loadOllamaModels()
  }, [loadProfiles, loadOllamaModels])

  const selectProfile = useCallback(async (id) => {
    try {
      const res = await fetch(`/api/config/profiles/${id}`)
      if (!res.ok) throw new Error('Profil introuvable')
      const data = await res.json()
      // Fusionner avec les valeurs par défaut pour garantir tous les champs
      const merged = {
        ...deepClone(DEFAULT_FORM),
        ...data,
        llm: { ...deepClone(DEFAULT_FORM.llm), ...(data.llm || {}) },
        tools: {
          sql: { ...deepClone(DEFAULT_FORM.tools.sql), ...(data.tools?.sql || {}) },
          rag: { ...deepClone(DEFAULT_FORM.tools.rag), ...(data.tools?.rag || {}) },
        },
        ui: { ...deepClone(DEFAULT_FORM.ui), ...(data.ui || {}) },
      }
      setSelectedId(id)
      setFormData(merged)
      setSavedData(deepClone(merged))
      setIsDirty(false)
    } catch {
      showMsg('error', 'Impossible de charger ce profil.')
    }
  }, [showMsg])

  const handleFormChange = useCallback((path, value) => {
    setFormData(prev => {
      const updated = setNestedValue(prev, path, value)
      return updated
    })
    setIsDirty(true)
  }, [])

  const handleSave = useCallback(async () => {
    if (!selectedId) return
    try {
      const res = await fetch(`/api/config/profiles/${selectedId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData),
      })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Erreur sauvegarde')
      }
      setSavedData(deepClone(formData))
      setIsDirty(false)
      showMsg('success', 'Profil sauvegardé avec succès.')
      await loadProfiles()
    } catch (e) {
      showMsg('error', e.message)
    }
  }, [selectedId, formData, showMsg, loadProfiles])

  const handleActivate = useCallback(async () => {
    if (!selectedId) return
    try {
      const res = await fetch(`/api/config/profiles/${selectedId}/activate`, { method: 'POST' })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Erreur activation')
      }
      showMsg('success', `Profil "${selectedId}" activé. Rafraîchissez l'aperçu pour voir les changements.`)
      await loadProfiles()
    } catch (e) {
      showMsg('error', e.message)
    }
  }, [selectedId, showMsg, loadProfiles])

  const handleDelete = useCallback(async (id) => {
    if (!window.confirm(`Supprimer le profil "${id}" ?`)) return
    try {
      const res = await fetch(`/api/config/profiles/${id}`, { method: 'DELETE' })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Erreur suppression')
      }
      showMsg('success', `Profil "${id}" supprimé.`)
      if (selectedId === id) {
        setSelectedId(null)
        setFormData(deepClone(DEFAULT_FORM))
        setSavedData(null)
        setIsDirty(false)
      }
      await loadProfiles()
    } catch (e) {
      showMsg('error', e.message)
    }
  }, [selectedId, showMsg, loadProfiles])

  const handleCreate = useCallback(async (name) => {
    try {
      const payload = { ...deepClone(DEFAULT_FORM), name }
      const res = await fetch('/api/config/profiles', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Erreur création')
      }
      const data = await res.json()
      setShowModal(false)
      showMsg('success', `Profil "${data.name}" créé.`)
      await loadProfiles()
      selectProfile(data.id)
    } catch (e) {
      showMsg('error', e.message)
    }
  }, [showMsg, loadProfiles, selectProfile])

  return (
    <div className="app-layout">
      <header className="app-header">
        <span className="app-logo">⚙</span>
        <h1>Config Studio</h1>
        <span className="app-subtitle">— Chatbot Personnalisable</span>
        <span className="app-header-spacer" />
        {selectedId && (
          <span style={{ fontSize: 12, color: '#94a3b8' }}>
            Édition : <strong style={{ color: '#e2e8f0' }}>{selectedId}</strong>
          </span>
        )}
      </header>

      {message && (
        <div className={`toast toast-${message.type}`}>
          {message.text}
        </div>
      )}

      <div className="app-body" style={{ gridTemplateColumns: `var(--sidebar-w) 1fr ${previewWidth}px` }}>
        <Sidebar
          profiles={profiles}
          selectedId={selectedId}
          onSelect={selectProfile}
          onNew={() => setShowModal(true)}
          onDelete={handleDelete}
        />

        <main className="editor-area">
          {selectedId ? (
            <>
              {isDirty && (
                <div className="dirty-banner">
                  Modifications non sauvegardées — pensez à sauvegarder avant d'activer.
                </div>
              )}
              <ProfileEditor
                profileId={selectedId}
                formData={formData}
                ollamaModels={ollamaModels}
                onChange={handleFormChange}
              />
            </>
          ) : (
            <div className="empty-state">
              <p>Sélectionnez un profil dans la liste de gauche ou créez-en un nouveau.</p>
            </div>
          )}
        </main>

        <div className="resize-handle" onMouseDown={handleResizeStart} />

        <aside className="preview-area">
          <ChatPreview
            selectedId={selectedId}
            isDirty={isDirty}
            onSave={handleSave}
            onActivate={handleActivate}
          />
        </aside>
      </div>

      {showModal && (
        <NewProfileModal
          onConfirm={handleCreate}
          onClose={() => setShowModal(false)}
        />
      )}
    </div>
  )
}
