import type { Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson } from './client'
import type { RequestListItem, RequestStatus, RequestType } from './requests'
import type { RoomType } from './rooms'

export const WEEK_CHOICES = [1, 2, 4, 8, 12, 26]

export interface WeekOccupation {
  week_start: string // lundi
  booked_hours: number
  rate: number // 0 à 1
}

export interface BuildingOccupation {
  building: string
  rooms: number
  booked_hours: number
  rate: number
}

export interface RoomOccupation {
  room_id: number
  code: string
  building: string
  room_type: RoomType
  bookings: number
  booked_hours: number
  rate: number
  weekly_rates: number[] // même ordre que weeks
}

export interface Occupation {
  period_start: string
  period_end: string
  hours_per_room_week: number
  room_count: number
  booked_hours: number
  available_hours: number
  rate: number
  weeks: WeekOccupation[]
  buildings: BuildingOccupation[]
  rooms: RoomOccupation[] // la plus demandée d'abord
  building: string | null
  building_options: string[]
  no_show: { available: boolean; rate: number | null; message: string | null }
}

export interface OccupationFilters {
  start: string // un jour de la première semaine ; vide : la semaine en cours et les précédentes
  weeks: number
  building: string
}

export function fetchOccupation(session: Session, filters: OccupationFilters): Promise<Occupation> {
  return apiJson<Occupation>(
    session,
    withQuery('/api/stats/occupation', { start: filters.start, weeks: filters.weeks, building: filters.building }),
  )
}

// Tableau de bord de la scolarité (SC-63)

export interface RequestStats {
  total: number
  by_status: Array<{ status: RequestStatus; count: number }> // ordre du cycle de vie
  by_type: Array<{ request_type: RequestType; count: number }> // du plus demandé au moins demandé
  decided: number
  average_processing_days: number | null // du dépôt à la décision
  recent: RequestListItem[]
}

export interface RequestStatsFilters {
  date_from: string
  date_to: string
  status: RequestStatus | ''
  type: RequestType | ''
  email: string
}

export function fetchRequestStats(session: Session, filters: RequestStatsFilters): Promise<RequestStats> {
  return apiJson<RequestStats>(
    session,
    withQuery('/api/stats/requests', {
      date_from: filters.date_from,
      date_to: filters.date_to,
      status: filters.status,
      type: filters.type,
      email: filters.email.trim(),
    }),
  )
}
