import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  fetchIncidentHistory,
  HISTORY_PAGE_SIZE,
  INCIDENT_CATEGORIES,
  INCIDENT_CATEGORY_LABELS,
  INCIDENT_STATUS_BADGES,
  INCIDENT_STATUS_LABELS,
  type IncidentCategory,
  type IncidentHistory,
  type IncidentHistoryFilters,
  type IncidentStatus,
} from '../api/incidents'
import { formatDateTime } from '../api/requests'
import { fetchRooms, type Room } from '../api/rooms'
import type { Session } from '../auth/session'
import { CheckIcon, ChevronLeftIcon, ChevronRightIcon, SearchIcon } from '../components/icons'
import { isValidIsoDate } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import './IncidentHistoryPage.css'

export const INCIDENT_HISTORY_PATH = '/gestion/incidents/historique'

const STATUSES = Object.keys(INCIDENT_STATUS_LABELS) as IncidentStatus[]

function filtersFromQuery(query: URLSearchParams): IncidentHistoryFilters {
  const room = query.get('salle') ?? ''
  const category = query.get('categorie') ?? ''
  const status = query.get('statut') ?? ''
  const from = query.get('du')
  const to = query.get('au')
  return {
    room_id: /^\d+$/.test(room) ? room : '',
    category: (INCIDENT_CATEGORIES as string[]).includes(category) ? (category as IncidentCategory) : '',
    status: (STATUSES as string[]).includes(status) ? (status as IncidentStatus) : '',
    date_from: isValidIsoDate(from) ? from : '',
    date_to: isValidIsoDate(to) ? to : '',
  }
}

function historyPath(filters: IncidentHistoryFilters, page = 1): string {
  return withQuery(INCIDENT_HISTORY_PATH, {
    salle: filters.room_id,
    categorie: filters.category,
    statut: filters.status,
    du: filters.date_from,
    au: filters.date_to,
    page: page > 1 ? page : undefined,
  })
}

export default function IncidentHistoryPage({ session, location }: { session: Session; location: Location }) {
  const applied = useMemo(() => filtersFromQuery(location.query), [location.query])
  const page = Math.max(1, Number(location.query.get('page')) || 1)
  const [form, setForm] = useState(applied)
  const [rooms, setRooms] = useState<Room[]>([])
  const [history, setHistory] = useState<IncidentHistory | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => setForm(applied), [applied])

  useEffect(() => {
    fetchRooms(session, { includeArchived: true })
      .then(setRooms)
      .catch(() => setRooms([]))
  }, [session])

  useEffect(() => {
    let active = true
    fetchIncidentHistory(session, applied, page)
      .then((result) => {
        if (!active) return
        setHistory(result)
        setError(null)
      })
      .catch((err) => active && setError(errorMessage(err)))
    return () => {
      active = false
    }
  }, [session, applied, page])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (form.date_from && form.date_to && form.date_from > form.date_to) {
      setError('La date « Du » doit précéder la date « Au ».')
      return
    }
    navigate(historyPath(form), { replace: true })
  }

  const filtered = Object.values(applied).some((value) => value !== '')
  const pages = history ? Math.max(1, Math.ceil(history.total / HISTORY_PAGE_SIZE)) : 1

  return (
    <>
      <Link to="/gestion/incidents" className="back-link">
        <ChevronLeftIcon />
        Retour aux incidents
      </Link>
      <header className="page-head">
        <div>
          <h1>Historique des incidents</h1>
          <p>Repérez les salles et les équipements qui tombent souvent en panne.</p>
        </div>
      </header>

      <form
        className="panel incident-history-filters"
        onSubmit={handleSubmit}
        role="search"
        aria-label="Filtrer l'historique des incidents"
      >
        <div className="field">
          <label htmlFor="history-room">Salle</label>
          <select
            id="history-room"
            className="select"
            value={form.room_id}
            onChange={(event) => setForm({ ...form, room_id: event.target.value })}
          >
            <option value="">Toutes les salles</option>
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.code}
                {room.status === 'archivee' ? ' (archivée)' : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="history-category">Catégorie</label>
          <select
            id="history-category"
            className="select"
            value={form.category}
            onChange={(event) => setForm({ ...form, category: event.target.value as IncidentCategory | '' })}
          >
            <option value="">Toutes les catégories</option>
            {INCIDENT_CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {INCIDENT_CATEGORY_LABELS[category]}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="history-status">Statut</label>
          <select
            id="history-status"
            className="select"
            value={form.status}
            onChange={(event) => setForm({ ...form, status: event.target.value as IncidentStatus | '' })}
          >
            <option value="">Tous les statuts</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {INCIDENT_STATUS_LABELS[status]}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="history-from">Signalés du</label>
          <input
            id="history-from"
            className="input"
            type="date"
            value={form.date_from}
            onChange={(event) => setForm({ ...form, date_from: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="history-to">Au</label>
          <input
            id="history-to"
            className="input"
            type="date"
            value={form.date_to}
            onChange={(event) => setForm({ ...form, date_to: event.target.value })}
          />
        </div>
        <div className="incident-history-actions">
          <button type="submit" className="button-primary">
            <SearchIcon />
            Rechercher
          </button>
          {filtered && (
            <Link to={INCIDENT_HISTORY_PATH} className="button-secondary">
              Effacer
            </Link>
          )}
        </div>
      </form>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {history === null && !error && <p className="loading">Chargement de l'historique…</p>}

      {history !== null && history.total === 0 && (
        <div className="empty-state">
          <CheckIcon className="empty-icon" />
          <p>{filtered ? 'Aucun incident ne correspond à ces critères.' : 'Aucun incident signalé.'}</p>
        </div>
      )}

      {history !== null && history.total > 0 && (
        <div className="incident-history">
          <section aria-labelledby="history-rooms-title">
            <h2 id="history-rooms-title">Incidents par salle</h2>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Salle</th>
                    <th scope="col">Bâtiment</th>
                    <th scope="col" className="is-number">
                      Incidents
                    </th>
                    <th scope="col" className="is-number">
                      Non résolus
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {history.rooms.map((room) => (
                    <tr key={room.room_id}>
                      <td className="cell-strong">
                        <Link to={historyPath({ ...applied, room_id: String(room.room_id) })}>{room.code}</Link>
                      </td>
                      <td>{room.building}</td>
                      <td className="is-number">{room.total}</td>
                      <td className="is-number">{room.unresolved}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section aria-labelledby="history-list-title">
            <h2 id="history-list-title">
              {history.total} incident{history.total > 1 ? 's' : ''}
              {pages > 1 && ` · page ${page} sur ${pages}`}
            </h2>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Signalé le</th>
                    <th scope="col">Salle</th>
                    <th scope="col">Catégorie</th>
                    <th scope="col">Description</th>
                    <th scope="col">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {history.items.map((incident) => (
                    <tr key={incident.id}>
                      <td>
                        {formatDateTime(incident.created_at)}
                        <span className="cell-muted incident-history-sub">par {incident.reporter_name}</span>
                      </td>
                      <td className="cell-strong">{incident.room_code}</td>
                      <td>{INCIDENT_CATEGORY_LABELS[incident.category]}</td>
                      <td className="incident-history-text">
                        {incident.description}
                        {incident.comments.map((comment) => (
                          <span key={comment.id} className="cell-muted incident-history-sub">
                            {comment.author_name} : {comment.body}
                          </span>
                        ))}
                      </td>
                      <td>
                        <span className={INCIDENT_STATUS_BADGES[incident.status]}>
                          {INCIDENT_STATUS_LABELS[incident.status]}
                        </span>
                        {incident.resolved_at && (
                          <span className="cell-muted incident-history-sub">
                            le {formatDateTime(incident.resolved_at)}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {pages > 1 && (
              <nav className="incident-history-pager" aria-label="Pages">
                {page > 1 ? (
                  <Link to={historyPath(applied, page - 1)} className="button-secondary">
                    <ChevronLeftIcon />
                    Précédente
                  </Link>
                ) : (
                  <span />
                )}
                <span>
                  Page {page} sur {pages}
                </span>
                {page < pages ? (
                  <Link to={historyPath(applied, page + 1)} className="button-secondary">
                    Suivante
                    <ChevronRightIcon />
                  </Link>
                ) : (
                  <span />
                )}
              </nav>
            )}
          </section>
        </div>
      )}
    </>
  )
}
