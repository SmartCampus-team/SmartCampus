
import type { Role, Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson } from './client'
import type { RoomType } from './rooms'

export type BookingStatus = 'en_attente' | 'confirmee' | 'refusee' | 'annulee' | 'non_honoree' | 'terminee'

export const BOOKING_STATUS_LABELS: Record<BookingStatus, string> = {
  en_attente: 'En attente de validation',
  confirmee: 'Confirmée',
  refusee: 'Refusée',
  annulee: 'Annulée',
  non_honoree: 'Non honorée',
  terminee: 'Terminée',
}

export interface BookingRoom {
  id: number
  code: string
  building: string
  room_type: RoomType
  capacity: number
}

export interface Booking {
  id: number
  room: BookingRoom
  date: string // AAAA-MM-JJ, à l'heure du campus
  start: string // HH:MM:SS
  end: string
  purpose: string
  participants: number
  status: BookingStatus
  created_at: string
  
  can_cancel: boolean
  cancel_refusal: string | null
  cancelled_at: string | null
  cancel_reason: string | null
 
  can_edit: boolean
  can_check_in: boolean
  check_in_until: string | null
  checked_in_at: string | null
 
  approval_reason: string | null
  decision_reason: string | null
  decided_at: string | null
  series_id: string | null 
}

export interface BookingInput {
  room_id: number
  date: string
  start: string 
  end: string
  purpose: string
  participants: number
}


export const BOOKING_STATUS_BADGES: Record<BookingStatus, string> = {
  confirmee: 'badge badge-success',
  en_attente: 'badge badge-warning',
  terminee: 'badge badge-info',
  non_honoree: 'badge badge-danger',
  annulee: 'badge badge-neutral',
  refusee: 'badge badge-danger',
}

export const MAX_BOOKING_MINUTES: Partial<Record<Role, number>> = { etudiant: 120, enseignant: 240 }


export function canBook(role: Role): boolean {
  return MAX_BOOKING_MINUTES[role] !== undefined
}

/** priority : l'enseignant prend la salle réservée par un étudiant (SCRUM-227). */
export function createBooking(session: Session, input: BookingInput, priority = false): Promise<Booking> {
  return apiJson<Booking>(session, '/api/bookings', 'POST', { ...input, priority })
}



export interface MyBookings {
  upcoming: Booking[] 
  past: Booking[] 
  cancelled: Booking[]
}

export function fetchMyBookings(session: Session): Promise<MyBookings> {
  return apiJson<MyBookings>(session, '/api/bookings/me')
}


export function cancelBooking(session: Session, id: number, reason?: string): Promise<Booking> {
  return apiJson<Booking>(session, `/api/bookings/${id}/cancel`, 'POST', reason ? { reason } : undefined)
}


export function checkInBooking(session: Session, id: number): Promise<Booking> {
  return apiJson<Booking>(session, `/api/bookings/${id}/check-in`, 'POST')
}

export function updateBooking(
  session: Session,
  id: number,
  changes: Partial<BookingInput>,
  priority = false,
): Promise<Booking> {
  return apiJson<Booking>(session, `/api/bookings/${id}`, 'PATCH', { ...changes, priority })
}

/** Message après la création : confirmée, ou partie en validation (SC-50). */
export function bookingCreatedTitle(booking: Booking): string {
  return booking.status === 'en_attente' ? 'Demande envoyée au gestionnaire des salles' : 'Réservation confirmée'
}



export interface Slot {
  date: string
  start: string
  end: string
}

export interface OccupiedSlot extends Slot {
  kind: 'reservation' | 'blocage'
  status: BookingStatus | null
  reason: string | null
  holder: { full_name: string; email: string; role: Role } | null
  mine: boolean
  can_take: boolean // réservation d'un étudiant que l'enseignant peut prendre
}

export interface BookingConflict {
  conflict: boolean
  occupied: OccupiedSlot[]
  rooms: BookingRoom[]
  slots: Slot[]
}

export function fetchConflict(
  session: Session,
  input: Omit<BookingInput, 'purpose'>,
  exclude?: number,
): Promise<BookingConflict> {
  const { room_id, date, start, end, participants } = input
  return apiJson<BookingConflict>(
    session,
    withQuery('/api/bookings/conflict', { room_id, date, start, end, participants, exclude }),
  )
}

export interface PendingBooking extends Booking {
  holder: { full_name: string; email: string; role: Role }
}

export function fetchPendingBookings(session: Session): Promise<PendingBooking[]> {
  return apiJson<PendingBooking[]>(session, '/api/bookings/pending')
}

export interface BookingListFilters {
  date_from: string
  date_to: string
  room_id: string
  holder: string
  statuses: BookingStatus[]
}

export interface BookingPage {
  items: PendingBooking[]
  total: number
  page: number
  page_size: number
}

export const BOOKINGS_PAGE_SIZE = 20

export function bookingListQuery(filters: BookingListFilters) {
  return {
    date_from: filters.date_from,
    date_to: filters.date_to,
    room_id: filters.room_id,
    holder: filters.holder.trim(),
    status: filters.statuses,
  }
}

export function fetchAllBookings(session: Session, filters: BookingListFilters, page: number): Promise<BookingPage> {
  return apiJson<BookingPage>(
    session,
    withQuery('/api/bookings', { ...bookingListQuery(filters), page, page_size: BOOKINGS_PAGE_SIZE }),
  )
}

export function approveBooking(session: Session, id: number): Promise<PendingBooking> {
  return apiJson<PendingBooking>(session, `/api/bookings/${id}/approve`, 'POST')
}

export function rejectBooking(session: Session, id: number, reason: string): Promise<PendingBooking> {
  return apiJson<PendingBooking>(session, `/api/bookings/${id}/reject`, 'POST', { reason })
}



export interface SeriesInput extends BookingInput {
  until: string 
}

export interface Occurrence {
  date: string
  start: string
  end: string
  available: boolean
  problem: string | null 
  priority: boolean // séance prise à un étudiant
}

export interface SeriesPreview {
  occurrences: Occurrence[]
  free: number
  conflicts: number
  approval_reason: string | null
}

export interface SeriesCreated {
  series_id: string
  created: Booking[]
  skipped: Occurrence[]
}


export interface SeriesSummary {
  count: number
  skipped: number
  last: string 
}


export function seriesText(series: SeriesSummary): string {
  const [year, month, day] = series.last.split('-')
  const skipped = series.skipped
    ? ` (${series.skipped} séance${series.skipped > 1 ? 's' : ''} en conflit écartée${series.skipped > 1 ? 's' : ''})`
    : ''
  return `Série hebdomadaire : ${series.count} réservations, jusqu'au ${day}/${month}/${year}${skipped}. `
}

export async function fetchSemesterEnd(session: Session): Promise<string> {
  return (await apiJson<{ semester_end: string }>(session, '/api/bookings/series/semester')).semester_end
}

export function previewSeries(session: Session, input: SeriesInput): Promise<SeriesPreview> {
  return apiJson<SeriesPreview>(session, '/api/bookings/series/preview', 'POST', input)
}

export function createSeries(session: Session, input: SeriesInput): Promise<SeriesCreated> {
  return apiJson<SeriesCreated>(session, '/api/bookings/series', 'POST', { ...input, skip_conflicts: true })
}

export async function cancelSeries(session: Session, seriesId: string): Promise<number> {
  return (await apiJson<{ cancelled: number }>(session, `/api/bookings/series/${seriesId}/cancel`, 'POST')).cancelled
}
