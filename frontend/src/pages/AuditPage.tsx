// Historique des actions sensibles (SC-60, EF-ADMIN-02, ENF-14) : acteur, action, cible et date de chaque
// ligne d'AuditLog, de la plus récente à la plus ancienne, 50 par page. Filtres par acteur (e-mail ou nom),
// type d'action et période. Lecture seule : aucune ligne ne se modifie ni ne se supprime.
// Réservé à l'administrateur. Adresse : #/admin/historique?acteur=…&action=…&du=…&au=…&page=2

import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AUDIT_PAGE_SIZE,
  fetchAuditActions,
  fetchAuditLog,
  type AuditAction,
  type AuditFilters,
  type AuditPage,
} from '../api/audit'
import { errorMessage } from '../api/client'
import { formatDateTime } from '../api/requests'
import type { Session } from '../auth/session'
import { ChevronLeftIcon, ChevronRightIcon, ClockIcon, SearchIcon } from '../components/icons'
import { isValidIsoDate } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import './AuditPage.css'

export const AUDIT_PATH = '/admin/historique'

type Form = Omit<AuditFilters, 'page'>

function filtersFromQuery(query: URLSearchParams): Form {
  const from = query.get('du') ?? ''
  const to = query.get('au') ?? ''
  return {
    actor: query.get('acteur') ?? '',
    action: query.get('action') ?? '',
    date_from: isValidIsoDate(from) ? from : '',
    date_to: isValidIsoDate(to) ? to : '',
  }
}

function auditPath(filters: Form, page = 1): string {
  return withQuery(AUDIT_PATH, {
    acteur: filters.actor.trim(),
    action: filters.action,
    du: filters.date_from,
    au: filters.date_to,
    page: page > 1 ? page : undefined,
  })
}

export default function AuditPage({ session, location }: { session: Session; location: Location }) {
  const applied = useMemo(() => filtersFromQuery(location.query), [location.query])
  const page = Math.max(1, Number(location.query.get('page')) || 1)
  const [form, setForm] = useState(applied)
  const [actions, setActions] = useState<AuditAction[]>([])
  const [result, setResult] = useState<AuditPage | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => setForm(applied), [applied])

  useEffect(() => {
    fetchAuditActions(session)
      .then(setActions)
      .catch(() => setActions([]))
  }, [session])

  useEffect(() => {
    let active = true
    fetchAuditLog(session, { ...applied, page })
      .then((data) => {
        if (!active) return
        setResult(data)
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
      setError('La date de début de la période doit précéder sa date de fin.')
      return
    }
    navigate(auditPath(form), { replace: true })
  }

  const pages = result ? Math.max(1, Math.ceil(result.total / AUDIT_PAGE_SIZE)) : 1
  const filtered = Object.values(applied).some((value) => value !== '')

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Historique</h1>
          <p>Qui a fait quoi et quand : les actions sensibles, de la plus récente à la plus ancienne.</p>
        </div>
      </header>

      <form className="panel audit-filters" onSubmit={handleSubmit} role="search" aria-label="Filtrer l'historique">
        <div className="field">
          <label htmlFor="audit-actor">Acteur</label>
          <input
            id="audit-actor"
            className="input"
            value={form.actor}
            maxLength={120}
            placeholder="E-mail ou nom"
            onChange={(event) => setForm({ ...form, actor: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="audit-action">Action</label>
          <select
            id="audit-action"
            className="select"
            value={form.action}
            onChange={(event) => setForm({ ...form, action: event.target.value })}
          >
            <option value="">Toutes les actions</option>
            {actions.map((item) => (
              <option key={item.action} value={item.action}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="audit-from">Du</label>
          <input
            id="audit-from"
            className="input"
            type="date"
            value={form.date_from}
            onChange={(event) => setForm({ ...form, date_from: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="audit-to">Au</label>
          <input
            id="audit-to"
            className="input"
            type="date"
            value={form.date_to}
            onChange={(event) => setForm({ ...form, date_to: event.target.value })}
          />
        </div>
        <div className="audit-filters-actions">
          <button type="submit" className="button-primary">
            <SearchIcon />
            Filtrer
          </button>
          {filtered && (
            <Link to={AUDIT_PATH} className="button-secondary">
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
      {result === null && !error && <p className="loading">Chargement de l'historique…</p>}

      {result !== null && result.total === 0 && (
        <div className="empty-state">
          <ClockIcon className="empty-icon" />
          <p>{filtered ? 'Aucune action ne correspond à ces critères.' : 'Aucune action enregistrée.'}</p>
        </div>
      )}

      {result !== null && result.total > 0 && (
        <section aria-labelledby="audit-total">
          <h2 id="audit-total" className="audit-total">
            {result.total} action{result.total > 1 ? 's' : ''}
            {pages > 1 && ` · page ${page} sur ${pages}`}
          </h2>
          <div className="table-wrap">
            <table className="data-table audit-table">
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Acteur</th>
                  <th scope="col">Action</th>
                  <th scope="col">Cible</th>
                  <th scope="col" className="col-optional">
                    Adresse IP
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((line) => (
                  <tr key={line.id}>
                    <td className="audit-date">{formatDateTime(line.created_at)}</td>
                    <td className="audit-actor">
                      {line.actor_name ?? <span className="cell-muted">Compte inconnu</span>}
                      {line.actor_email && <span className="cell-muted audit-email">{line.actor_email}</span>}
                    </td>
                    <td className="audit-action">
                      <span className="cell-strong">{line.action_label}</span>
                      <span className="cell-muted audit-code">{line.action}</span>
                    </td>
                    <td className="audit-target">{line.target ?? '—'}</td>
                    <td className="col-optional cell-muted">{line.ip_address ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {pages > 1 && (
            <nav className="audit-pager" aria-label="Pages">
              {page > 1 ? (
                <Link to={auditPath(applied, page - 1)} className="button-secondary">
                  <ChevronLeftIcon />
                  Plus récentes
                </Link>
              ) : (
                <span />
              )}
              <span>
                Page {page} sur {pages}
              </span>
              {page < pages ? (
                <Link to={auditPath(applied, page + 1)} className="button-secondary">
                  Plus anciennes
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
