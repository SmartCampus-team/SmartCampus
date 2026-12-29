import type { Session } from '../auth/session'
import { withQuery } from '../router'
import { bookingListQuery, type BookingListFilters } from './bookings'
import { authFetch } from './client'
import type { OccupationFilters } from './stats'

async function download(session: Session, path: string, fallback: string): Promise<void> {
  const response = await authFetch(session, path)
  const name = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? fallback
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function exportBookings(session: Session, filters: BookingListFilters): Promise<void> {
  return download(session, withQuery('/api/exports/bookings', bookingListQuery(filters)), 'reservations.csv')
}

export function exportOccupation(session: Session, filters: OccupationFilters): Promise<void> {
  return download(session, withQuery('/api/exports/occupation', { ...filters }), 'occupation.csv')
}
