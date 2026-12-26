

import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  fetchAllRequests,
  formatDate,
  formatDateTime,
  REQUEST_STATUS_LABELS,
  REQUEST_STATUSES,
  REQUEST_TYPE_LABELS,
  REQUEST_TYPES,
  REQUESTS_PAGE_SIZE,
  type RequestPage,
  type RequestStatus,
  type RequestType,
} from '../api/requests'
import type { Session } from '../auth/session'
import LateBadge from '../components/LateBadge'
import RequestStatusBadge from '../components/RequestStatusBadge'
import { ChevronLeftIcon, ChevronRightIcon, FileIcon, SearchIcon } from '../components/icons'
import { isValidIsoDate } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import { requestPath } from './RequestDetailPage'
import './AllRequestsPage.css'

interface Props {
  session: Session
  location: Location
  pending: boolean 
}

interface Filters {
  q: string
  status: RequestStatus | ''
  type: RequestType | ''
  from: string
  to: string
  late: boolean
}

export const ALL_REQUESTS_PATH = '/scolarite/demandes'
export const PENDING_REQUESTS_PATH = '/scolarite/demandes/en-attente'
export const LATE_REQUESTS_PATH = `${PENDING_REQUESTS_PATH}?retard=oui`

function filtersFromQuery(query: URLSearchParams): Filters {
  const status = query.get('statut')
  const type = query.get('type')
  const from = query.get('du') ?? ''
  const to = query.get('au') ?? ''
  return {
    q: query.get('q') ?? '',
    status: REQUEST_STATUSES.includes(status as RequestStatus) ? (status as RequestStatus) : '',
    type: REQUEST_TYPES.includes(type as RequestType) ? (type as RequestType) : '',
    from: isValidIsoDate(from) ? from : '',
    to: isValidIsoDate(to) ? to : '',
    late: query.get('retard') === 'oui',
  }
}

function listPath(base: string, filters: Filters, page = 1): string {
  return withQuery(base, {
    q: filters.q.trim(),
    statut: base === PENDING_REQUESTS_PATH ? '' : filters.status,
    type: filters.type,
    du: filters.from,
    au: filters.to,
    retard: filters.late ? 'oui' : undefined,
    page: page > 1 ? page : undefined,
  })
}

export default function AllRequestsPage({ session, location, pending }: Props) {
  const base = pending ? PENDING_REQUESTS_PATH : ALL_REQUESTS_PATH
  const applied = useMemo(() => filtersFromQuery(location.query), [location.query])
  const page = Math.max(1, Number(location.query.get('page')) || 1)
  const [form, setForm] = useState(applied)
  const [result, setResult] = useState<RequestPage | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => setForm(applied), [applied])

  useEffect(() => {
    let active = true
    fetchAllRequests(session, {
      q: applied.q,
      status: pending ? 'en_attente' : applied.status,
      type: applied.type,
      date_from: applied.from,
      date_to: applied.to,
      late: applied.late,
      page,
    })
      .then((data) => {
        if (!active) return
        setResult(data)
        setError(null)
      })
      .catch((err) => active && setError(errorMessage(err)))
    return () => {
      active = false
    }
  }, [session, applied, page, pending])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    navigate(listPath(base, form), { replace: true })
  }

  const pages = result ? Math.max(1, Math.ceil(result.total / REQUESTS_PAGE_SIZE)) : 1
  const filtered = Object.values(applied).some((value) => value !== '' && value !== false)
  const here = listPath(base, applied, page)

  return (
    <>
      <header className="page-head">
        <div>
          <h1>{pending ? 'Demandes en attente' : 'Toutes les demandes'}</h1>
          <p>
            {pending
              ? 'Les demandes qui attendent une prise en charge, la plus ancienne en premier.'
              : 'Toutes les demandes des étudiants, la plus ancienne en premier.'}
          </p>
        </div>
      </header>

      <nav className="requests-views" aria-label="Vues des demandes">
        <Link to={ALL_REQUESTS_PATH} aria-current={pending ? undefined : 'page'}>
          Toutes les demandes
        </Link>
        <Link to={PENDING_REQUESTS_PATH} aria-current={pending ? 'page' : undefined}>
          En attente
        </Link>
      </nav>

      <form className="panel requests-filters" onSubmit={handleSubmit} role="search" aria-label="Filtrer les demandes">
        <div className="field requests-filters-wide">
          <label htmlFor="all-q">Numéro ou e-mail de l'étudiant</label>
          <input
            id="all-q"
            className="input"
            value={form.q}
            maxLength={120}
            placeholder="DA-2026-00042 ou prenom.nom@usms.ac.ma"
            onChange={(event) => setForm({ ...form, q: event.target.value })}
          />
        </div>
        {!pending && (
          <div className="field">
            <label htmlFor="all-status">Statut</label>
            <select
              id="all-status"
              className="select"
              value={form.status}
              onChange={(event) => setForm({ ...form, status: event.target.value as RequestStatus | '' })}
            >
              <option value="">Tous les statuts</option>
              {REQUEST_STATUSES.map((value) => (
                <option key={value} value={value}>
                  {REQUEST_STATUS_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="field">
          <label htmlFor="all-type">Type</label>
          <select
            id="all-type"
            className="select"
            value={form.type}
            onChange={(event) => setForm({ ...form, type: event.target.value as RequestType | '' })}
          >
            <option value="">Tous les types</option>
            {REQUEST_TYPES.map((value) => (
              <option key={value} value={value}>
                {REQUEST_TYPE_LABELS[value]}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="all-from">Déposée du</label>
          <input
            id="all-from"
            className="input"
            type="date"
            value={form.from}
            onChange={(event) => setForm({ ...form, from: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="all-to">au</label>
          <input
            id="all-to"
            className="input"
            type="date"
            value={form.to}
            onChange={(event) => setForm({ ...form, to: event.target.value })}
          />
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={form.late}
            onChange={(event) => setForm({ ...form, late: event.target.checked })}
          />
          En retard seulement
        </label>
        <div className="requests-filters-actions">
          <button type="submit" className="button-primary">
            <SearchIcon />
            Rechercher
          </button>
          {filtered && (
            <Link to={base} className="button-secondary">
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
      {result === null && !error && <p className="loading">Chargement des demandes…</p>}

      {result !== null && result.total === 0 && (
        <div className="empty-state">
          <FileIcon className="empty-icon" />
          <p>
            {filtered
              ? 'Aucune demande ne correspond à ces critères.'
              : pending
                ? 'Aucune demande en attente : tout est pris en charge.'
                : 'Aucune demande pour le moment.'}
          </p>
        </div>
      )}

      {result !== null && result.total > 0 && (
        <section aria-labelledby="requests-total">
          <h2 id="requests-total" className="requests-total">
            {result.total} demande{result.total > 1 ? 's' : ''}
            {pages > 1 && ` · page ${page} sur ${pages}`}
          </h2>
          <div className="table-wrap">
            <table className="data-table requests-table">
              <thead>
                <tr>
                  <th scope="col">Numéro</th>
                  <th scope="col">Étudiant</th>
                  <th scope="col">Type</th>
                  <th scope="col">Statut</th>
                  <th scope="col">Déposée le</th>
                  <th scope="col">Mise à jour</th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((item) => (
                  <tr key={item.id}>
                    <td className="cell-strong">
                      <Link to={requestPath(item.id, here)}>{item.number}</Link>
                    </td>
                    <td>
                      {item.student.full_name}
                      <span className="cell-muted requests-email">{item.student.email}</span>
                    </td>
                    <td>{REQUEST_TYPE_LABELS[item.request_type]}</td>
                    <td>
                      <RequestStatusBadge status={item.status} /> {item.late && <LateBadge />}
                    </td>
                    <td>{formatDate(item.created_at)}</td>
                    <td>{formatDateTime(item.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {pages > 1 && (
            <nav className="requests-pager" aria-label="Pages">
              {page > 1 ? (
                <Link to={listPath(base, applied, page - 1)} className="button-secondary">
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
                <Link to={listPath(base, applied, page + 1)} className="button-secondary">
                  Suivante
                  <ChevronRightIcon />
                </Link>
              ) : (
                <span />
              )}
            </nav>
          )}
        </section>
      )}
    </>
  )
}
