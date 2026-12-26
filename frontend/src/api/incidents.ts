

import type { Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson, authFetch } from './client'
import { ATTACHMENT_MAX_BYTES } from './requests'
import type { RoomStatus } from './rooms'

export type IncidentCategory =
  'audiovisuel' | 'informatique' | 'electricite' | 'climatisation' | 'mobilier' | 'proprete' | 'autre'

export type IncidentStatus = 'ouvert' | 'en_cours' | 'resolu'

export const INCIDENT_CATEGORIES: IncidentCategory[] = [
  'audiovisuel',
  'informatique',
  'electricite',
  'climatisation',
  'mobilier',
  'proprete',
  'autre',
]

export const INCIDENT_CATEGORY_LABELS: Record<IncidentCategory, string> = {
  audiovisuel: 'Audiovisuel',
  informatique: 'Informatique et réseau',
  electricite: 'Électricité et éclairage',
  climatisation: 'Chauffage et climatisation',
  mobilier: 'Mobilier',
  proprete: 'Propreté',
  autre: 'Autre',
}


export const INCIDENT_CATEGORY_HINTS: Record<IncidentCategory, string> = {
  audiovisuel: 'vidéoprojecteur, écran, son',
  informatique: 'ordinateurs, réseau, Wi-Fi',
  electricite: 'prises, éclairage',
  climatisation: 'chauffage, climatisation, aération',
  mobilier: 'tables, chaises, tableau',
  proprete: 'salle sale, poubelles pleines',
  autre: 'tout autre problème',
}

export const INCIDENT_STATUS_LABELS: Record<IncidentStatus, string> = {
  ouvert: 'Ouvert',
  en_cours: 'En cours',
  resolu: 'Résolu',
}

export const INCIDENT_STATUS_BADGES: Record<IncidentStatus, string> = {
  ouvert: 'badge badge-warning',
  en_cours: 'badge badge-info',
  resolu: 'badge badge-success',
}

export interface IncidentComment {
  id: number
  author_name: string
  body: string
  created_at: string
}

export interface Incident {
  id: number
  room_id: number
  room_code: string
  room_building: string
  room_status: RoomStatus
  category: IncidentCategory
  description: string
  status: IncidentStatus
  reporter_name: string
  has_photo: boolean
  created_at: string
  updated_at: string
  comments: IncidentComment[] 
  assignee_name: string | null 
  taken_at: string | null
  resolved_at: string | null
}

export interface IncidentInput {
  room_id: number
  category: IncidentCategory
  description: string
  photo: File | null
}

export const INCIDENT_DESCRIPTION_MIN = 10
export const INCIDENT_DESCRIPTION_MAX = 2000


export const PHOTO_ACCEPT = '.jpg,.jpeg,.png,image/jpeg,image/png'
export const PHOTO_RULES = 'JPG ou PNG · 5 Mo au plus'


export function photoProblem(file: File): string | null {
  if (!/\.(jpe?g|png)$/i.test(file.name)) {
    return `« ${file.name} » n'est pas une photo JPG ou PNG : seuls ces formats sont acceptés.`
  }
  if (file.size === 0) return `« ${file.name} » est vide.`
  if (file.size > ATTACHMENT_MAX_BYTES) return `« ${file.name} » dépasse 5 Mo : choisissez un fichier plus léger.`
  return null
}


export async function reportIncident(session: Session, input: IncidentInput): Promise<Incident> {
  const body = new FormData()
  body.append('room_id', String(input.room_id))
  body.append('category', input.category)
  body.append('description', input.description)
  if (input.photo) body.append('photo', input.photo)
  const response = await authFetch(session, '/api/incidents', { method: 'POST', body })
  return response.json()
}


export function fetchIncidents(session: Session, status?: IncidentStatus): Promise<Incident[]> {
  return apiJson<Incident[]>(session, status ? `/api/incidents?status=${status}` : '/api/incidents')
}


export interface IncidentHistoryFilters {
  room_id: string
  category: IncidentCategory | ''
  status: IncidentStatus | ''
  date_from: string
  date_to: string
}

export interface RoomIncidents {
  room_id: number
  code: string
  building: string
  total: number
  unresolved: number
}

export interface IncidentHistory {
  items: Incident[]
  total: number
  page: number
  page_size: number
  rooms: RoomIncidents[]
}

export const HISTORY_PAGE_SIZE = 20

export function fetchIncidentHistory(
  session: Session,
  filters: IncidentHistoryFilters,
  page: number,
): Promise<IncidentHistory> {
  return apiJson<IncidentHistory>(
    session,
    withQuery('/api/incidents/search', { ...filters, page, page_size: HISTORY_PAGE_SIZE }),
  )
}

export function fetchMyIncidents(session: Session): Promise<Incident[]> {
  return apiJson<Incident[]>(session, '/api/incidents/me')
}


export async function fetchIncidentPhoto(session: Session, id: number): Promise<string> {
  const response = await authFetch(session, `/api/incidents/${id}/photo`)
  return URL.createObjectURL(await response.blob())
}


export function takeIncident(session: Session, id: number): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/take`, 'POST')
}


export function commentIncident(session: Session, id: number, body: string): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/comments`, 'POST', { body })
}


export function closeIncidentRoom(session: Session, id: number, reason: string): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/out-of-service`, 'POST', { reason })
}

export function resolveIncident(session: Session, id: number, comment: string): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/resolve`, 'POST', { comment: comment || null })
}
