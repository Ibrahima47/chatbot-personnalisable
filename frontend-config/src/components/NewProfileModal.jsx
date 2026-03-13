import { useState } from 'react'

export default function NewProfileModal({ onConfirm, onClose }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')

  const handleSubmit = (e) => {
    e.preventDefault()
    const trimmed = name.trim()
    if (!trimmed) {
      setError('Le nom ne peut pas être vide.')
      return
    }
    if (trimmed.length < 2) {
      setError('Le nom doit contenir au moins 2 caractères.')
      return
    }
    onConfirm(trimmed)
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={e => e.stopPropagation()}>
        <h2>Nouveau profil</h2>
        <form onSubmit={handleSubmit}>
          <div className="field">
            <label>Nom du profil</label>
            <input
              type="text"
              value={name}
              onChange={e => { setName(e.target.value); setError('') }}
              placeholder="Ex: Chatbot RH, Assistant Commercial..."
              autoFocus
            />
            {error && <span className="field-hint" style={{ color: '#ef4444' }}>{error}</span>}
            <span className="field-hint">
              L&apos;identifiant sera généré automatiquement à partir du nom (ex: &ldquo;Mon Bot&rdquo; → <code>mon_bot</code>).
            </span>
          </div>
          <div className="modal-actions">
            <button type="button" className="btn-secondary" onClick={onClose}>Annuler</button>
            <button type="submit" className="btn-primary" disabled={!name.trim()}>Créer</button>
          </div>
        </form>
      </div>
    </div>
  )
}
