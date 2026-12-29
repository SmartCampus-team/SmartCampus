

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
  number: string 
  request_type: RequestType
  description: string
  status: RequestStatus
  created_at: string 
  updated_at: string 
  student: RequestStudent
  agent: RequestStudent | null 
  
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


export function formatDateTime(iso: string): string {
  const moment = new Date(iso)
  const time = moment.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  return `${moment.toLocaleDateString('fr-FR')} à ${time}`
}

export interface RequestFilters {
  q?: string 
  status?: RequestStatus | ''
  type?: RequestType | ''
}


export function fetchMyRequests(session: Session, filters: RequestFilters = {}): Promise<RequestSummary[]> {
  return apiJson<RequestSummary[]>(session, withQuery('/api/requests/me', { ...filters }))
}


export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('fr-FR')
}


export interface HistoryLine {
  id: number
  from_status: RequestStatus | null
  to_status: RequestStatus
  comment: string | null
  author: { full_name: string; role: Role }
  created_at: string
}


export interface Attachment {
  id: number
  filename: string
  content_type: string 
  size: number 
  created_at: string
  uploaded_by: { full_name: string; role: Role }
}


export interface RequestDetail extends AdminRequest {
  history: HistoryLine[]
  attachments: Attachment[]
}


export function fetchRequest(session: Session, id: number): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}`)
}



export interface RequestListItem extends RequestSummary {
  student: RequestStudent
  late: boolean
}

export interface RequestPage {
  items: RequestListItem[]
  total: number 
  page: number
  page_size: number
}

export interface AllRequestsFilters extends RequestFilters {
  date_from?: string 
  date_to?: string
  late?: boolean
  page?: number
}

export const REQUESTS_PAGE_SIZE = 20


export function fetchAllRequests(session: Session, filters: AllRequestsFilters): Promise<RequestPage> {
  return apiJson<RequestPage>(session, withQuery('/api/requests', { ...filters, page_size: REQUESTS_PAGE_SIZE }))
}


export function takeRequest(session: Session, id: number): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/take`, 'POST')
}


export function fetchRequestAgents(session: Session): Promise<RequestStudent[]> {
  return apiJson<RequestStudent[]>(session, '/api/requests/agents')
}

export function reassignRequest(
  session: Session,
  id: number,
  agentId: number,
  comment: string,
): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/reassign`, 'POST', { agent_id: agentId, comment })
}

export function acceptRequest(session: Session, id: number, comment: string): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/accept`, 'POST', { comment })
}

export function refuseRequest(session: Session, id: number, comment: string): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/refuse`, 'POST', { comment })
}


export function askForInfo(session: Session, id: number, comment: string): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/ask-info`, 'POST', { comment })
}


export function closeRequest(session: Session, id: number): Promise<RequestDetail> {
  return apiJson<RequestDetail>(session, `/api/requests/${id}/close`, 'POST')
}


export const MAX_COMMENT = 1000



export const ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024
export const ATTACHMENT_MAX_COUNT = 3
export const ATTACHMENT_ACCEPT = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png'


export function attachmentProblem(file: File): string | null {
  if (!/\.(pdf|jpe?g|png)$/i.test(file.name)) {
    return `« ${file.name} » n'est pas un PDF, un JPG ou un PNG : seuls ces formats sont acceptés.`
  }
  if (file.size === 0) return `« ${file.name} » est vide.`
  if (file.size > ATTACHMENT_MAX_BYTES) return `« ${file.name} » dépasse 5 Mo : choisissez un fichier plus léger.`
  return null
}


export function formatSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`
  return `${(bytes / (1024 * 1024)).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo`
}


export async function uploadAttachment(session: Session, id: number, file: File): Promise<RequestDetail> {
  const body = new FormData()
  body.append('file', file)
  const response = await authFetch(session, `/api/requests/${id}/attachments`, { method: 'POST', body })
  return response.json()
}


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



export interface StudentSummary {
  counts: {
    deposited: number 
    en_attente: number
    en_cours: number
    infos_demandees: number 
    acceptee: number
    refusee: number
    terminee: number
  }
  latest: RequestSummary[] 
}

export function fetchMySummary(session: Session): Promise<StudentSummary> {
  return apiJson<StudentSummary>(session, '/api/requests/me/summary')
}
