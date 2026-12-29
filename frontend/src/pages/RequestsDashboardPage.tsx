

import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  formatDateTime,
  REQUEST_STATUS_LABELS,
  REQUEST_STATUSES,
  REQUEST_TYPE_LABELS,
  REQUEST_TYPES,
  type RequestStatus,
  type RequestType,
} from '../api/requests'
import { fetchRequestStats, type RequestStats, type RequestStatsFilters } from '../api/stats'
import type { Session } from '../auth/session'
import { ChartCard, formatNumber, RankedBars } from '../components/Charts'
import LateBadge from '../components/LateBadge'
import RequestStatusBadge from '../components/RequestStatusBadge'
import StatTile from '../components/StatTile'
import { SearchIcon } from '../components/icons'
import { isValidIsoDate } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import { LATE_REQUESTS_PATH } from './AllRequestsPage'
import { requestPath } from './RequestDetailPage'
import './RequestsDashboardPage.css'

export const REQUESTS_DASHBOARD_PATH = '/scolarite/tableau-de-bord'

const EMPTY: RequestStatsFilters = { date_from: '', date_to: '', status: '', type: '', email: '' }

function filtersFromQuery(query: URLSearchParams): RequestStatsFilters {
  const from = query.get('du') ?? ''
  const to = query.get('au') ?? ''
  const status = query.get('statut') ?? ''
  const type = query.get('type') ?? ''
  return {
    date_from: isValidIsoDate(from) ? from : '',
    date_to: isValidIsoDate(to) ? to : '',
    status: (REQUEST_STATUSES as string[]).includes(status) ? (status as RequestStatus) : '',
    type: (REQUEST_TYPES as string[]).includes(type) ? (type as RequestType) : '',
    email: query.get('email') ?? '',
  }
}

function dashboardPath(filters: RequestStatsFilters): string {
  return withQuery(REQUESTS_DASHBOARD_PATH, {
    du: filters.date_from,
    au: filters.date_to,
    statut: filters.status,
    type: filters.type,
    email: filters.email.trim(),
  })
}

const formatCount = (value: number) => formatNumber(value)


const SHORT_STATUS: Record<RequestStatus, string> = {
  en_attente: 'En attente',
  en_cours: 'En cours',
  infos_demandees: 'Compléments demandés',
  acceptee: 'Acceptée',
  refusee: 'Refusée',
  terminee: 'Terminée',
}

export default function RequestsDashboardPage({ session, location }: { session: Session; location: Location }) {
  const applied = useMemo(() => filtersFromQuery(location.query), [location.query])
  const [form, setForm] = useState(applied)
  const [stats, setStats] = useState<RequestStats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => setForm(applied), [applied])

  useEffect(() => {
    let active = true
    setLoading(true)
    fetchRequestStats(session, applied)
      .then((result) => {
        if (!active) return
        setStats(result)
        setError(null)
      })
      .catch((err) => active && setError(errorMessage(err)))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [session, applied])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (form.date_from && form.date_to && form.date_from > form.date_to) {
      setError('La date « Du » doit précéder la date « Au ».')
      return
    }
    navigate(dashboardPath(form), { replace: true })
  }

  const filtered = Object.values(applied).some((value) => value !== '')
  const count = (status: RequestStatus) => stats?.by_status.find((item) => item.status === status)?.count ?? 0
  const statusData = (stats?.by_status ?? []).map((item) => ({
    name: SHORT_STATUS[item.status],
    value: item.count,
    detail: REQUEST_STATUS_LABELS[item.status],
  }))
  const typeData = (stats?.by_type ?? [])
    .filter((item) => item.count > 0)
    .map((item) => ({ name: REQUEST_TYPE_LABELS[item.request_type], value: item.count }))

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Tableau de bord des demandes</h1>
          <p>Où en sont les demandes administratives, pour repérer les retards et répartir la charge du service.</p>
        </div>
      </header>

      <form
        className="panel dashboard-filters"
        onSubmit={handleSubmit}
        role="search"
        aria-label="Filtrer les indicateurs"
      >
        <div className="field">
          <label htmlFor="dashboard-from">Déposées du</label>
          <input
            id="dashboard-from"
            className="input"
            type="date"
            value={form.date_from}
            onChange={(event) => setForm({ ...form, date_from: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="dashboard-to">Au</label>
          <input
            id="dashboard-to"
            className="input"
            type="date"
            value={form.date_to}
            onChange={(event) => setForm({ ...form, date_to: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="dashboard-status">Statut</label>
          <select
            id="dashboard-status"
            className="select"
            value={form.status}
            onChange={(event) => setForm({ ...form, status: event.target.value as RequestStatus | '' })}
          >
            <option value="">Tous les statuts</option>
            {REQUEST_STATUSES.map((status) => (
              <option key={status} value={status}>
                {REQUEST_STATUS_LABELS[status]}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="dashboard-type">Type</label>
          <select
            id="dashboard-type"
            className="select"
            value={form.type}
            onChange={(event) => setForm({ ...form, type: event.target.value as RequestType | '' })}
          >
            <option value="">Tous les types</option>
            {REQUEST_TYPES.map((type) => (
              <option key={type} value={type}>
                {REQUEST_TYPE_LABELS[type]}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="dashboard-email">E-mail de l'étudiant</label>
          <input
            id="dashboard-email"
            className="input"
            value={form.email}
            maxLength={120}
            placeholder="prenom.nom@usms.ac.ma"
            onChange={(event) => setForm({ ...form, email: event.target.value })}
          />
        </div>
        <div className="dashboard-filters-actions">
          <button type="submit" className="button-primary">
            <SearchIcon />
            Appliquer
          </button>
          {filtered && (
            <button
              type="button"
              className="button-secondary"
              onClick={() => navigate(dashboardPath(EMPTY), { replace: true })}
            >
              Effacer
            </button>
          )}
        </div>
      </form>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {stats === null && !error && <p className="loading">Calcul des indicateurs…</p>}

      {stats !== null && (
        <div className={loading ? 'dashboard is-refreshing' : 'dashboard'} aria-busy={loading}>
          <div className="stat-tiles">
            <StatTile
              label="Demandes"
              value={formatCount(stats.total)}
              hint={filtered ? 'avec ces filtres' : 'toutes'}
            />
            <StatTile label="En attente" value={formatCount(count('en_attente'))} hint="pas encore prises en charge" />
            <StatTile
              label="En retard"
              value={formatCount(stats.late)}
              hint={`en attente depuis plus de ${stats.late_days} jour${stats.late_days > 1 ? 's' : ''} ouvré${stats.late_days > 1 ? 's' : ''}`}
            />
            <StatTile
              label="En cours"
              value={formatCount(count('en_cours') + count('infos_demandees'))}
              hint={`dont ${count('infos_demandees')} en attente de compléments`}
            />
            <StatTile
              label="Délai moyen de traitement"
              value={
                stats.average_processing_days === null
                  ? '—'
                  : `${formatNumber(stats.average_processing_days)} jour${stats.average_processing_days >= 2 ? 's' : ''}`
              }
              hint={
                stats.decided === 0
                  ? 'aucune demande décidée'
                  : `du dépôt à la décision, sur ${stats.decided} demande${stats.decided > 1 ? 's' : ''} décidée${stats.decided > 1 ? 's' : ''}`
              }
              muted={stats.average_processing_days === null}
            />
          </div>

          {stats.late > 0 && (
            <p className="notice notice-error dashboard-late">
              {stats.late} demande{stats.late > 1 ? 's' : ''} en retard.{' '}
              <Link to={LATE_REQUESTS_PATH}>Traiter les demandes en retard</Link>
            </p>
          )}

          <div className="chart-grid">
            <ChartCard title="Demandes par statut" note="Dans l'ordre du traitement.">
              <RankedBars data={statusData} format={formatCount} label="Demandes par statut" integer />
            </ChartCard>
            <ChartCard title="Demandes par type" note="Du type le plus demandé au moins demandé.">
              {typeData.length > 0 ? (
                <RankedBars data={typeData} format={formatCount} label="Demandes par type" integer />
              ) : (
                <p className="chart-empty">Aucune demande.</p>
              )}
            </ChartCard>
          </div>

          <section className="dashboard-recent" aria-labelledby="dashboard-recent-title">
            <h2 id="dashboard-recent-title">Demandes récentes</h2>
            {stats.recent.length === 0 ? (
              <p className="chart-empty">Aucune demande ne correspond à ces filtres.</p>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Numéro</th>
                      <th scope="col">Type</th>
                      <th scope="col">Étudiant</th>
                      <th scope="col">Statut</th>
                      <th scope="col" className="col-optional">
                        Déposée le
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.recent.map((request) => (
                      <tr key={request.id}>
                        <td className="cell-strong">
                          <Link to={requestPath(request.id)}>{request.number}</Link>
                        </td>
                        <td>{REQUEST_TYPE_LABELS[request.request_type]}</td>
                        <td>
                          {request.student.full_name}
                          <span className="cell-muted dashboard-email">{request.student.email}</span>
                        </td>
                        <td>
                          <RequestStatusBadge status={request.status} /> {request.late && <LateBadge />}
                        </td>
                        <td className="col-optional">{formatDateTime(request.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </>
  )
}
