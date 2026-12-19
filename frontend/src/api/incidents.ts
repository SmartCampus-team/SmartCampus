// Incidents dans les salles (SC-55, EF-INCID-01) : un étudiant ou un enseignant signale une panne
// (salle, catégorie, description, photo facultative) ; le gestionnaire voit tous les incidents.
// SC-56 (EF-INCID-02) : chacun suit ses signalements et lit les commentaires du gestionnaire.
// SC-57 (EF-INCID-03) : le gestionnaire prend en charge, commente et clôture un incident.

import type { Session } from '../auth/session'
import { apiJson, authFetch } from './client'
import { ATTACHMENT_MAX_BYTES } from './requests'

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

/** Exemples affichés dans la liste des catégories du formulaire */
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
  category: IncidentCategory
  description: string
  status: IncidentStatus
  reporter_name: string
  has_photo: boolean
  created_at: string
  updated_at: string
  comments: IncidentComment[] // du plus ancien au plus récent (SC-56)
  assignee_name: string | null // gestionnaire qui l'a pris en charge (SC-57)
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

// Photo facultative : contrôlée comme une pièce de SC-44, mais seulement JPG ou PNG
export const PHOTO_ACCEPT = '.jpg,.jpeg,.png,image/jpeg,image/png'
export const PHOTO_RULES = 'JPG ou PNG · 5 Mo au plus'

/** Raison du refus d'une photo avant l'envoi ; null si elle peut partir. L'API vérifie le type réel. */
export function photoProblem(file: File): string | null {
  if (!/\.(jpe?g|png)$/i.test(file.name)) {
    return `« ${file.name} » n'est pas une photo JPG ou PNG : seuls ces formats sont acceptés.`
  }
  if (file.size === 0) return `« ${file.name} » est vide.`
  if (file.size > ATTACHMENT_MAX_BYTES) return `« ${file.name} » dépasse 5 Mo : choisissez un fichier plus léger.`
  return null
}

/** Signalement (multipart) ; l'incident naît « Ouvert ». */
export async function reportIncident(session: Session, input: IncidentInput): Promise<Incident> {
  const body = new FormData()
  body.append('room_id', String(input.room_id))
  body.append('category', input.category)
  body.append('description', input.description)
  if (input.photo) body.append('photo', input.photo)
  const response = await authFetch(session, '/api/incidents', { method: 'POST', body })
  return response.json()
}

/** Tous les incidents, pour le gestionnaire ; le plus récent d'abord. */
export function fetchIncidents(session: Session, status?: IncidentStatus): Promise<Incident[]> {
  return apiJson<Incident[]>(session, status ? `/api/incidents?status=${status}` : '/api/incidents')
}

/** « Mes signalements » (SC-56) : seulement ceux de l'utilisateur connecté, le plus récent d'abord. */
export function fetchMyIncidents(session: Session): Promise<Incident[]> {
  return apiJson<Incident[]>(session, '/api/incidents/me')
}

/** La photo, lue par l'API avec le jeton (aucune adresse publique) ; à libérer avec URL.revokeObjectURL. */
export async function fetchIncidentPhoto(session: Session, id: number): Promise<string> {
  const response = await authFetch(session, `/api/incidents/${id}/photo`)
  return URL.createObjectURL(await response.blob())
}

/** Prise en charge (SC-57) : Ouvert → En cours. */
export function takeIncident(session: Session, id: number): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/take`, 'POST')
}

/** Commentaire visible par l'auteur du signalement (SC-57). */
export function commentIncident(session: Session, id: number, body: string): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/comments`, 'POST', { body })
}

/** Clôture (SC-57) : En cours → Résolu, avec un dernier commentaire facultatif. */
export function resolveIncident(session: Session, id: number, comment: string): Promise<Incident> {
  return apiJson<Incident>(session, `/api/incidents/${id}/resolve`, 'POST', { comment: comment || null })
}
