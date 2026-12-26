import { useEffect, useState } from 'react'
import { checkInBooking, fetchMyBookings, type Booking } from '../api/bookings'
import { errorMessage } from '../api/client'
import type { Session } from '../auth/session'
import { CheckIcon } from '../components/icons'
import { shortTime } from '../dates'
import './CheckInBanner.css'

const REFRESH_MS = 60_000

interface Props {
  session: Session
  roomId: number
  onCheckedIn: () => void
}

export default function CheckInBanner({ session, roomId, onCheckedIn }: Props) {
  const [booking, setBooking] = useState<Booking | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let active = true
    const load = () =>
      fetchMyBookings(session)
        .then(({ upcoming }) => {
          if (active) setBooking(upcoming.find((item) => item.room.id === roomId && item.can_check_in) ?? null)
        })
        .catch(() => {
          if (active) setBooking(null)
        })
    load()
    const timer = window.setInterval(load, REFRESH_MS)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [session, roomId])

  async function confirm(current: Booking) {
    setBusy(true)
    setError(null)
    try {
      await checkInBooking(session, current.id)
      setMessage(`Présence confirmée : la salle est à vous jusqu'à ${shortTime(current.end)}.`)
      setBooking(null)
      onCheckedIn()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      {message && (
        <p className="notice notice-success planning-status" role="status">
          {message}
        </p>
      )}
      {booking && (
        <section className="panel check-in" aria-label="Confirmer ma présence">
          <p>
            <strong>
              Votre réservation : {shortTime(booking.start)} – {shortTime(booking.end)}
            </strong>
            Confirmez votre présence avant {shortTime(booking.check_in_until ?? booking.end)}, sinon la salle est
            libérée.
          </p>
          <button type="button" className="button-primary" onClick={() => confirm(booking)} disabled={busy}>
            <CheckIcon />
            {busy ? 'Confirmation…' : 'Confirmer ma présence'}
          </button>
          {error && (
            <p className="notice notice-error" role="alert">
              {error}
            </p>
          )}
        </section>
      )}
    </>
  )
}
