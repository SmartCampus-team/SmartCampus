// Historique des actions sensibles (SC-60, EF-ADMIN-02, ENF-14) : lignes d'AuditLog, la plus récente
// d'abord, filtrées par acteur, type d'action et période. Lecture seule.

import type { Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson } from './client'

export const AUDIT_PAGE_SIZE = 50

export interface AuditLine {
  id: number
  created_at: string
  actor_email: string | null
  actor_name: string | null
  action: string
  action_label: string
  target: string | null
  ip_address: string | null
}

export interface AuditPage {
  items: AuditLine[]
  total: number
  page: number
  page_size: number
}

export interface AuditAction {
  action: string
  label: string
}

export interface AuditFilters {
  actor: string
  action: string
  date_from: string
  date_to: string
  page: number
}

export function fetchAuditLog(session: Session, filters: AuditFilters): Promise<AuditPage> {
  return apiJson<AuditPage>(
    session,
    withQuery('/api/audit', {
      actor: filters.actor.trim(),
      action: filters.action,
      date_from: filters.date_from,
      date_to: filters.date_to,
      page: filters.page > 1 ? filters.page : undefined,
      page_size: AUDIT_PAGE_SIZE,
    }),
  )
}

export function fetchAuditActions(session: Session): Promise<AuditAction[]> {
  return apiJson<AuditAction[]>(session, '/api/audit/actions')
}
