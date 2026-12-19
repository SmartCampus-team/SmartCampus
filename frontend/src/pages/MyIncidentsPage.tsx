// « Mes signalements » (SC-56, EF-INCID-02) : les incidents signalés par l'utilisateur connecté, avec la
// salle, la catégorie, la date et le statut (Ouvert, En cours ou Résolu), et les commentaires du
// gestionnaire. L'API ne renvoie que ses propres signalements. Adresse : #/incidents

import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import {
  fetchMyIncidents,
  INCIDENT_CATEGORY_LABELS,
  INCIDENT_STATUS_BADGES,
  INCIDENT_STATUS_LABELS,
  type Incident,
} from '../api/incidents'
import { formatDateTime } from '../api/requests'
import type { Session } from '../auth/session'
import IncidentComments from '../components/IncidentComments'
import IncidentPhoto from '../components/IncidentPhoto'
import { AlertIcon, ClockIcon, MapPinIcon, PlusIcon } from '../components/icons'
import { Link } from '../router'
import { REPORT_INCIDENT_PATH } from './ReportIncidentPage'
import './IncidentsPage.css'

export const MY_INCIDENTS_PATH = '/incidents'

/** Ce que le statut veut dire pour l'auteur du signalement */
const STATUS_HINTS: Record<Incident['status'], string> = {
  ouvert: "Signalé : le gestionnaire des salles ne l'a pas encore pris en charge.",
  en_cours: 'Pris en charge : la réparation est en cours.',
  resolu: 'Résolu : la panne est réparée.',
}

export default function MyIncidentsPage({ session }: { session: Session }) {
  const [incidents, setIncidents] = useState<Incident[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchMyIncidents(session)
      .then(setIncidents)
      .catch((err) => setError(errorMessage(err)))
  }, [session])

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Mes signalements</h1>
          <p>Suivez les incidents que vous avez signalés et lisez les commentaires du gestionnaire des salles.</p>
        </div>
        <Link to={REPORT_INCIDENT_PATH} className="button-primary">
          <PlusIcon />
          Signaler un incident
        </Link>
      </header>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {incidents === null && !error && <p className="loading">Chargement de vos signalements…</p>}

      {incidents !== null && incidents.length === 0 && (
        <div className="empty-state">
          <AlertIcon className="empty-icon" />
          <p>Vous n'avez signalé aucun incident. Une panne dans une salle ? Signalez-la depuis sa fiche ou ici.</p>
          <Link to={REPORT_INCIDENT_PATH} className="button-secondary">
            Signaler un incident
          </Link>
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
              <p className="incident-status-hint">{STATUS_HINTS[incident.status]}</p>
              <p className="incident-description">{incident.description}</p>
              <ul className="incident-meta">
                <li>
                  <MapPinIcon />
                  {incident.room_building}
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
              <section className="incident-thread" aria-label={`Commentaires sur l'incident n°${incident.id}`}>
                <h3>Commentaires du gestionnaire</h3>
                <IncidentComments comments={incident.comments} />
              </section>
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
