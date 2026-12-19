// Incidents des salles, pour le gestionnaire (SC-55, EF-INCID-01) : tous les signalements, le plus récent
// d'abord, filtrés par statut au besoin. Adresse : #/gestion/incidents

import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import {
  fetchIncidents,
  INCIDENT_CATEGORY_LABELS,
  INCIDENT_STATUS_BADGES,
  INCIDENT_STATUS_LABELS,
  type Incident,
  type IncidentStatus,
} from '../api/incidents'
import { formatDateTime } from '../api/requests'
import type { Session } from '../auth/session'
import IncidentPhoto from '../components/IncidentPhoto'
import { AlertIcon, CheckIcon, ClockIcon, MapPinIcon, UserIcon } from '../components/icons'
import { Link } from '../router'
import './IncidentsPage.css'

export const INCIDENTS_PATH = '/gestion/incidents'

const FILTERS: Array<{ value: IncidentStatus | ''; label: string }> = [
  { value: '', label: 'Tous les statuts' },
  { value: 'ouvert', label: 'Ouverts' },
  { value: 'en_cours', label: 'En cours' },
  { value: 'resolu', label: 'Résolus' },
]

export default function IncidentsPage({ session }: { session: Session }) {
  const [status, setStatus] = useState<IncidentStatus | ''>('')
  const [incidents, setIncidents] = useState<Incident[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    fetchIncidents(session, status || undefined)
      .then((result) => {
        if (!active) return
        setIncidents(result)
        setError(null)
      })
      .catch((err) => active && setError(errorMessage(err)))
    return () => {
      active = false
    }
  }, [session, status])

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Incidents</h1>
          <p>
            Pannes et problèmes signalés dans les salles par les étudiants et les enseignants, le plus récent d'abord.
          </p>
        </div>
      </header>

      <div className="toolbar">
        <div className="toolbar-filters">
          <div className="field">
            <label htmlFor="incident-status">Statut</label>
            <select
              id="incident-status"
              className="select"
              value={status}
              onChange={(event) => setStatus(event.target.value as IncidentStatus | '')}
            >
              {FILTERS.map((filter) => (
                <option key={filter.value} value={filter.value}>
                  {filter.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        {incidents && (
          <p className="toolbar-count">
            {incidents.length} incident{incidents.length > 1 ? 's' : ''}
          </p>
        )}
      </div>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {incidents === null && !error && <p className="loading">Chargement des incidents…</p>}

      {incidents !== null && incidents.length === 0 && (
        <div className="empty-state">
          <CheckIcon className="empty-icon" />
          <p>{status ? `Aucun incident « ${INCIDENT_STATUS_LABELS[status]} ».` : 'Aucun incident signalé.'}</p>
        </div>
      )}

      {incidents !== null && incidents.length > 0 && (
        <ul className="incidents">
          {incidents.map((incident) => (
            <li key={incident.id} className="panel incident">
              <div className="incident-head">
                <h2>
                  <AlertIcon />
                  <Link to={`/salles/${incident.room_id}`} className="incident-room">
                    Salle {incident.room_code}
                  </Link>
                  <span className="incident-category">{INCIDENT_CATEGORY_LABELS[incident.category]}</span>
                </h2>
                <span className={INCIDENT_STATUS_BADGES[incident.status]}>
                  {INCIDENT_STATUS_LABELS[incident.status]}
                </span>
              </div>
              <p className="incident-description">{incident.description}</p>
              <ul className="incident-meta">
                <li>
                  <MapPinIcon />
                  {incident.room_building}
                </li>
                <li>
                  <UserIcon />
                  {incident.reporter_name}
                </li>
                <li>
                  <ClockIcon />
                  Signalé le {formatDateTime(incident.created_at)}
                </li>
              </ul>
              {incident.has_photo && (
                <div className="incident-actions">
                  <IncidentPhoto session={session} incident={incident} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
