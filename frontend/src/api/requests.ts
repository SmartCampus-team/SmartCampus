// Demandes administratives des étudiants : dépôt (SC-34, EF-REQ-01, EF-REQ-02), « Mes demandes »
// (SC-35, EF-REQ-04), détail (SC-36, EF-REQ-05), liste de la scolarité (SC-37, EF-REQ-08),
// traitement (SC-38), historique des statuts (SC-39, EF-REQ-13), décision (SC-40, EF-REQ-11)
// demande de compléments (SC-41, EF-REQ-10), pièces justificatives (SC-44, EF-REQ-03, RG-16)
// complément de l'étudiant (SC-42, EF-REQ-06) et clôture (SC-43, EF-REQ-12).

import type { Role, Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson, authFetch } from './client'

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
  // Décision (SC-40) : réponse visible par l'étudiant (motif d'un refus), date et agent
  response: string | null
  decided_at: string | null
  decided_by: RequestStudent | null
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

/** Un changement de statut (SC-39) ; `from_status` est absent pour le dépôt. */
export interface HistoryLine {
  id: number
  from_status: RequestStatus | null
  to_status: RequestStatus
  comment: string | null
  author: { full_name: string; role: Role }
  created_at: string
}

/** Une pièce justificative (SC-44) : son contenu se télécharge seulement par l'API. */
export interface Attachment {
  id: number
  filename: string
  content_type: string // type réel : application/pdf, image/jpeg ou image/png
  size: number // octets
  created_at: string
  uploaded_by: { full_name: string; role: Role }
}

/** La demande, son historique (le plus récent d'abord) et ses pièces jointes. */
export interface RequestDetail extends AdminRequest {
  history: HistoryLine[]
  attachments: Attachment[]
}

/** Détail d'une demande (SC-36) : 404 pour la demande d'un autre étudiant. */
export function fetchRequest(session: Session, id: number): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}`)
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

// Traitement par la scolarité (SC-38) : chaque action renvoie la demande à jour, avec son historique (SC-39)

/** Prise en charge : En attente → En cours de traitement ; l'agent connecté devient responsable. */
export function takeRequest(session: Session, id: number): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/take`, 'POST')
}

/** Acceptation (SC-40) : En cours de traitement → Acceptée ; message facultatif pour l'étudiant. */
export function acceptRequest(session: Session, id: number, comment: string): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/accept`, 'POST', { comment })
}

/** Refus (SC-40, RG-15) : motif obligatoire, visible par l'étudiant ; Refusée est un statut final. */
export function refuseRequest(session: Session, id: number, comment: string): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/refuse`, 'POST', { comment })
}

/** Compléments (SC-41, RG-15) : commentaire obligatoire, visible par l'étudiant sur le détail. */
export function askForInfo(session: Session, id: number, comment: string): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/ask-info`, 'POST', { comment })
}

/** Clôture (SC-43) : Acceptée → Terminée, une fois le document remis ; statut final. */
export function closeRequest(session: Session, id: number): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/close`, 'POST')
}

/** Longueur maximale d'un commentaire de la scolarité (motif, message, compléments demandés). */
export const MAX_COMMENT = 1000

// Pièces justificatives (SC-44, RG-16) : PDF, JPG ou PNG, 5 Mo au plus, 3 par demande.
// L'API vérifie le type réel du fichier ; les contrôles ci-dessous donnent seulement la raison plus tôt.

export const ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024
export const ATTACHMENT_MAX_COUNT = 3
export const ATTACHMENT_ACCEPT = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png'

/** Raison du refus d'un fichier avant l'envoi ; null s'il peut partir. */
export function attachmentProblem(file: File): string | null {
  if (!/\.(pdf|jpe?g|png)$/i.test(file.name)) {
    return `« ${file.name} » n'est pas un PDF, un JPG ou un PNG : seuls ces formats sont acceptés.`
  }
  if (file.size === 0) return `« ${file.name} » est vide.`
  if (file.size > ATTACHMENT_MAX_BYTES) return `« ${file.name} » dépasse 5 Mo : choisissez un fichier plus léger.`
  return null
}

/** « 340 Ko », « 1,2 Mo » */
export function formatSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`
  return `${(bytes / (1024 * 1024)).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo`
}

/** Envoi multipart d'une pièce, tant que la demande est « En attente » ; renvoie la demande à jour. */
export async function uploadAttachment(session: Session, id: number, file: File): Promise<RequestDetail> {
  const body = new FormData()
  body.append('file', file)
  const response = await authFetch(session, `/api/requests/${id}/attachments`, { method: 'POST', body })
  return response.json()
}

/** Complément de l'étudiant (SC-42) : un message, une pièce ou les deux ; la demande reprend son traitement. */
export async function completeRequest(
  session: Session,
  id: number,
  message: string,
  file: File | null,
): Promise<RequestDetail> {
  const body = new FormData()
  body.append('message', message)
  if (file) body.append('file', file)
  const response = await authFetch(session, `/api/requests/${id}/complete`, { method: 'POST', body })
  return response.json()
}

/** Téléchargement par l'API, jeton compris : aucune pièce n'a d'adresse publique. */
export async function downloadAttachment(session: Session, requestId: number, attachment: Attachment): Promise<void> {
  const response = await authFetch(session, `/api/requests/${requestId}/attachments/${attachment.id}`)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = attachment.filename
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Accueil de l'étudiant (SC-62, EF-REQ-07) : ses demandes par statut et les 5 dernières

export interface StudentSummary {
  counts: {
    deposited: number // toutes les demandes déposées
    en_attente: number
    en_cours: number
    infos_demandees: number // une action est attendue de l'étudiant
    acceptee: number
    refusee: number
    terminee: number
  }
  latest: RequestSummary[] // la dernière mise à jour d'abord
}

export function fetchMySummary(session: Session): Promise<StudentSummary> {
  return apiJson<StudentSummary>(session, '/api/requests/me/summary')
}
