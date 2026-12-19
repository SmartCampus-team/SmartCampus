// Accueil de l'étudiant (SC-62, EF-REQ-07) : en arrivant, il voit où en sont ses demandes (déposées, en
// attente, acceptées, refusées), celles qui attendent un complément de sa part, ses dernières demandes et
// ses dernières notifications. « Nouvelle demande » ouvre le formulaire de SC-34.

import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { fetchNotifications, formatNotificationDate, type AppNotification } from '../api/notifications'
import { fetchMySummary, formatDateTime, REQUEST_TYPE_LABELS, type StudentSummary } from '../api/requests'
import type { Session } from '../auth/session'
import RequestStatusBadge from '../components/RequestStatusBadge'
import StatTile from '../components/StatTile'
import { BellIcon, FileIcon, InfoIcon, PlusIcon } from '../components/icons'
import { Link, withQuery } from '../router'
import { requestPath } from './RequestDetailPage'
import './StudentHome.css'

const NOTIFICATION_COUNT = 5

export default function StudentHome({ session }: { session: Session }) {
  const [summary, setSummary] = useState<StudentSummary | null>(null)
  const [notifications, setNotifications] = useState<AppNotification[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchMySummary(session)
      .then(setSummary)
      .catch((err) => setError(errorMessage(err)))
    fetchNotifications(session, NOTIFICATION_COUNT)
      .then((result) => setNotifications(result.items))
      .catch(() => setNotifications([]))
  }, [session])

  const toComplete = summary?.counts.infos_demandees ?? 0

  return (
    <section className="home-section student-home" aria-labelledby="student-home-title">
      <div className="student-home-head">
        <h2 id="student-home-title" className="home-section-title">
          Mes demandes
        </h2>
        <Link to="/demandes/nouvelle" className="button-primary">
          <PlusIcon />
          Nouvelle demande
        </Link>
      </div>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {summary === null && !error && <p className="loading">Chargement de vos demandes…</p>}

      {summary !== null && (
        <>
          <div className="stat-tiles">
            <StatTile label="Déposées" value={String(summary.counts.deposited)} />
            <StatTile
              label="En attente"
              value={String(summary.counts.en_attente)}
              hint={summary.counts.en_cours ? `et ${summary.counts.en_cours} en cours de traitement` : undefined}
            />
            <StatTile label="Acceptées" value={String(summary.counts.acceptee)} />
            <StatTile label="Refusées" value={String(summary.counts.refusee)} />
          </div>

          {toComplete > 0 && (
            <p className="notice student-home-action" role="status">
              <InfoIcon />
              <span>
                {toComplete === 1
                  ? 'Une demande attend un complément de votre part.'
                  : `${toComplete} demandes attendent un complément de votre part.`}{' '}
                <Link to={withQuery('/demandes', { statut: 'infos_demandees' })}>Les voir</Link>
              </span>
            </p>
          )}

          <div className="student-home-grid">
            <section className="panel student-home-card" aria-labelledby="student-latest-title">
              <div className="student-home-card-head">
                <h3 id="student-latest-title">Dernières demandes</h3>
                <Link to="/demandes">Toutes mes demandes</Link>
              </div>
              {summary.latest.length === 0 ? (
                <p className="student-home-empty">
                  <FileIcon />
                  Vous n'avez déposé aucune demande.
                </p>
              ) : (
                <ul className="student-home-list">
                  {summary.latest.map((request) => (
                    <li key={request.id}>
                      <div>
                        <Link to={requestPath(request.id, '/')} className="student-home-number">
                          {request.number}
                        </Link>
                        <span>
                          {REQUEST_TYPE_LABELS[request.request_type]} · mise à jour le{' '}
                          {formatDateTime(request.updated_at)}
                        </span>
                      </div>
                      <RequestStatusBadge status={request.status} />
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel student-home-card" aria-labelledby="student-notifications-title">
              <div className="student-home-card-head">
                <h3 id="student-notifications-title">Dernières notifications</h3>
                <Link to="/notifications">Toutes les notifications</Link>
              </div>
              {notifications !== null && notifications.length === 0 && (
                <p className="student-home-empty">
                  <BellIcon />
                  Aucune notification pour le moment.
                </p>
              )}
              {notifications !== null && notifications.length > 0 && (
                <ul className="student-home-list">
                  {notifications.map((notification) => (
                    <li key={notification.id} className={notification.read_at ? undefined : 'is-unread'}>
                      <div>
                        {notification.link ? (
                          <Link to={notification.link} className="student-home-title">
                            {notification.title}
                          </Link>
                        ) : (
                          <span className="student-home-title">{notification.title}</span>
                        )}
                        <span>
                          {formatNotificationDate(notification.created_at)}
                          {notification.read_at ? '' : ' · non lue'}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
    </section>
  )
}
