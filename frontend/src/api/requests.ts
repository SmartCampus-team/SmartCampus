// Demandes administratives des étudiants : dépôt (SC-34, EF-REQ-01, EF-REQ-02), « Mes demandes »
// (SC-35, EF-REQ-04), détail (SC-36, EF-REQ-05) et liste de la scolarité (SC-37, EF-REQ-08).

import type { Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson } from './client'

export type RequestType =
  'attestation_scolarite' | 'releve_notes' | 'certificat_reussite' | 'demande_stage' | 'reclamation' | 'autre'

export const REQUEST_TYPE_LABELS: Record<RequestType, string> = {
  attestation_scolarite: 'Attestation de scolarité',
  releve_notes: 'Relevé de notes',
  certificat_reussite: 'Certificat de réussite',
  demande_stage: 'Demande de stage',
  reclamation: 'Réclamation administrative',
  autre: 'Autre',
}

export const REQUEST_TYPES = Object.keys(REQUEST_TYPE_LABELS) as RequestType[]

// Cycle de vie d'une demande (RG-13, tableau 13 du cahier des charges)
export type RequestStatus = 'en_attente' | 'en_cours' | 'infos_demandees' | 'acceptee' | 'refusee' | 'terminee'

export const REQUEST_STATUS_LABELS: Record<RequestStatus, string> = {
  en_attente: 'En attente',
  en_cours: 'En cours de traitement',
  infos_demandees: 'Informations complémentaires demandées',
  acceptee: 'Acceptée',
  refusee: 'Refusée',
  terminee: 'Terminée',
}

export interface RequestStudent {
  id: number
  full_name: string
  email: string
}

export const REQUEST_STATUSES = Object.keys(REQUEST_STATUS_LABELS) as RequestStatus[]

/** Ligne d'une liste de demandes (SC-35) */
export interface RequestSummary {
  id: number
  number: string
  request_type: RequestType
  status: RequestStatus
  created_at: string
  updated_at: string
}

export interface AdminRequest {
  id: number
  number: string // DA-AAAA-NNNNN
  request_type: RequestType
  description: string
  status: RequestStatus
  created_at: string // date de dépôt
  updated_at: string // dernière mise à jour
  student: RequestStudent
  agent: RequestStudent | null // agent responsable, depuis la prise en charge (SC-38)
}

export interface RequestInput {
  request_type: RequestType
  description: string
}

export function createRequest(session: Session, input: RequestInput): Promise<AdminRequest> {
  return apiJson<AdminRequest>(session, '/api/requests', 'POST', input)
}

/** « 24/11/2026 à 10:42 » : un instant renvoyé par l'API, à l'heure de l'ordinateur. */
export function formatDateTime(iso: string): string {
  const moment = new Date(iso)
  const time = moment.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  return `${moment.toLocaleDateString('fr-FR')} à ${time}`
}

export interface RequestFilters {
  q?: string // numéro ou partie du numéro
  status?: RequestStatus | ''
  type?: RequestType | ''
}

/** Mes demandes (SC-35) : l'API ne renvoie que celles de l'étudiant connecté. */
export function fetchMyRequests(session: Session, filters: RequestFilters = {}): Promise<RequestSummary[]> {
  return apiJson<RequestSummary[]>(session, withQuery('/api/requests/me', { ...filters }))
}

/** « 24/11/2026 » */
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('fr-FR')
}

/** Détail d'une demande (SC-36) : 404 pour la demande d'un autre étudiant. */
export function fetchRequest(session: Session, id: number): Promise<AdminRequest> {
  return apiJson<AdminRequest>(session, `/api/requests/${id}`)
}

// Toutes les demandes, pour la scolarité (SC-37, EF-REQ-08)

export interface RequestListItem extends RequestSummary {
  student: RequestStudent
}

export interface RequestPage {
  items: RequestListItem[]
  total: number // toutes pages confondues
  page: number
  page_size: number
}

export interface AllRequestsFilters extends RequestFilters {
  date_from?: string // AAAA-MM-JJ
  date_to?: string
  page?: number
}

export const REQUESTS_PAGE_SIZE = 20

/** Toutes les demandes, la plus ancienne d'abord ; q cherche dans le numéro et l'e-mail de l'étudiant. */
export function fetchAllRequests(session: Session, filters: AllRequestsFilters): Promise<RequestPage> {
  return apiJson<RequestPage>(session, withQuery('/api/requests', { ...filters, page_size: REQUESTS_PAGE_SIZE }))
}

// Traitement par la scolarité (SC-38) : chaque action renvoie la demande à jour

/** Prise en charge : En attente → En cours de traitement ; l'agent connecté devient responsable. */
export function takeRequest(session: Session, id: number): Promise<AdminRequest> {
  return apiJson<AdminRequest>(session, `/api/requests/${id}/take`, 'POST')
}
