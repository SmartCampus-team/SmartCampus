// Incidents des salles, pour le gestionnaire (SC-55, EF-INCID-01) : tous les signalements, le plus récent
// d'abord, filtrés par statut au besoin. Adresse : #/gestion/incidents
// SC-57 (EF-INCID-03) : écran de traitement. « Prendre en charge » fait passer un incident Ouvert « En cours » ;
// « Commenter » écrit un commentaire visible par l'auteur ; « Clôturer » le fait passer « Résolu ».

import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import {
  fetchIncidents,
  INCIDENT_CATEGORY_LABELS,
  INCIDENT_STATUS_BADGES,
  INCIDENT_STATUS_LABELS,
  takeIncident,
  type Incident,
  type IncidentStatus,
} from '../api/incidents'
import { formatDateTime } from '../api/requests'
import type { Session } from '../auth/session'
import IncidentComments from '../components/IncidentComments'
import IncidentPhoto from '../components/IncidentPhoto'
import { AlertIcon, CheckIcon, ClockIcon, MapPinIcon, PencilIcon, UserIcon } from '../components/icons'
import { Link } from '../router'
import IncidentActionDialog, { type IncidentAction } from './IncidentActionDialog'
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
  const [message, setMessage] = useState<string | null>(null) // SC-57 : résultat de la dernière action
  const [busy, setBusy] = useState<number | null>(null)
  const [dialog, setDialog] = useState<{ incident: Incident; action: IncidentAction } | null>(null)

  const load = useCallback(
    () =>
      fetchIncidents(session, status || undefined)
        .then((result) => {
          setIncidents(result)
          setError(null)
        })
        .catch((err) => setError(errorMessage(err))),
    [session, status],
  )

  useEffect(() => {
    load()
  }, [load])

  async function take(incident: Incident) {
    setBusy(incident.id)
    setMessage(null)
    try {
      await takeIncident(session, incident.id)
      setMessage(`Incident n°${incident.id} pris en charge : il passe « En cours ». Son auteur est prévenu.`)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleDone(updated: Incident) {
    setMessage(
      updated.status === 'resolu'
        ? `Incident n°${updated.id} clôturé : il passe « Résolu ». Son auteur est prévenu.`
        : `Commentaire ajouté à l'incident n°${updated.id} : son auteur le voit dans « Mes signalements ».`,
    )
    setDialog(null)
    await load()
  }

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
      {message && (
        <p className="notice notice-success" role="status">
          {message}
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
              {incident.assignee_name && incident.taken_at && (
                <p className="incident-progress">
                  Pris en charge par {incident.assignee_name} le {formatDateTime(incident.taken_at)}
                  {incident.resolved_at && ` · résolu le ${formatDateTime(incident.resolved_at)}`}
                </p>
              )}
              {incident.comments.length > 0 && (
                <section className="incident-thread" aria-label={`Commentaires sur l'incident n°${incident.id}`}>
                  <h3>Commentaires</h3>
                  <IncidentComments comments={incident.comments} />
                </section>
              )}
              <div className="incident-actions">
                {incident.status === 'ouvert' && (
                  <button
                    type="button"
                    className="button-primary"
                    onClick={() => take(incident)}
                    disabled={busy === incident.id}
                  >
                    <CheckIcon />
                    Prendre en charge
                  </button>
                )}
                {incident.status === 'en_cours' && (
                  <button
                    type="button"
                    className="button-primary"
                    onClick={() => {
                      setMessage(null)
                      setDialog({ incident, action: 'resolve' })
                    }}
                  >
                    <CheckIcon />
                    Clôturer
                  </button>
                )}
                {incident.status !== 'resolu' && (
                  <button
                    type="button"
                    className="button-secondary"
                    onClick={() => {
                      setMessage(null)
                      setDialog({ incident, action: 'comment' })
                    }}
                  >
                    <PencilIcon />
                    Commenter
                  </button>
                )}
                {incident.has_photo && <IncidentPhoto session={session} incident={incident} />}
              </div>
            </li>
          ))}
        </ul>
      )}

      {dialog && (
        <IncidentActionDialog
          session={session}
          incident={dialog.incident}
          action={dialog.action}
          onClose={() => setDialog(null)}
          onDone={handleDone}
        />
      )}
    </>
  )
}
