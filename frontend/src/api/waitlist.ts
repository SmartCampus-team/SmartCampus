import type { Session } from '../auth/session'
import type { BookingRoom, Slot } from './bookings'
import { apiJson } from './client'

export interface WaitlistEntry extends Slot {
  id: number
  room: BookingRoom
  notified_at: string | null
}

export interface WaitlistInput extends Slot {
  room_id: number
}

export function fetchMyWaitlist(session: Session): Promise<WaitlistEntry[]> {
  return apiJson<WaitlistEntry[]>(session, '/api/waitlist/me')
}

export function joinWaitlist(session: Session, input: WaitlistInput): Promise<WaitlistEntry> {
  return apiJson<WaitlistEntry>(session, '/api/waitlist', 'POST', input)
}

export function leaveWaitlist(session: Session, id: number): Promise<void> {
  return apiJson<void>(session, `/api/waitlist/${id}`, 'DELETE')
}
