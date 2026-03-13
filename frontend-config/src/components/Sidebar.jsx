export default function Sidebar({ profiles, selectedId, onSelect, onNew, onDelete }) {
  return (
    <nav className="sidebar">
      <div className="sidebar-title">Profils</div>
      <div className="sidebar-list">
        {profiles.map((p) => (
          <div
            key={p.id}
            className={`sidebar-item${selectedId === p.id ? ' active' : ''}`}
            onClick={() => onSelect(p.id)}
          >
            <span className="sidebar-item-name" title={p.description || p.name}>
              {p.name}
            </span>
            {p.active && <span className="badge-active">actif</span>}
            {p.id !== 'default' && (
              <button
                className="sidebar-delete-btn"
                title="Supprimer ce profil"
                onClick={(e) => { e.stopPropagation(); onDelete(p.id) }}
              >
                ×
              </button>
            )}
          </div>
        ))}
      </div>
      <button className="sidebar-new-btn" onClick={onNew}>
        + Nouveau profil
      </button>
    </nav>
  )
}
