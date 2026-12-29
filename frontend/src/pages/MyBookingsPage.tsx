

import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import {
  BOOKING_STATUS_BADGES,
  BOOKING_STATUS_LABELS,
  cancelSeries,
  checkInBooking,
  fetchMyBookings,
  type Booking,
  type MyBookings,
} from '../api/bookings'
import { errorMessage } from '../api/client'
import type { Session } from '../auth/session'
import {
  CalendarCheckIcon,
  CalendarIcon,
  CheckIcon,
  ClockIcon,
  CloseIcon,
  MapPinIcon,
  PencilIcon,
  SearchIcon,
  UsersIcon,
} from '../components/icons'
import { formatLongDate, parseIsoDate, shortTime } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import Dialog from '../components/Dialog'
import BookingDialog from './BookingDialog'
import CancelBookingDialog from './CancelBookingDialog'
import { planningPath } from './RoomPlanningPage'
import WaitlistPanel from './WaitlistPanel'
import './MyBookingsPage.css'

interface Props {
  session: Session
  location: Location
}

type Tab = keyof MyBookings

const REFRESH_MS = 60_000

const TABS: { id: Tab; param: string; label: string; empty: string }[] = [
  { id: 'upcoming', param: 'a-venir', label: 'À venir', empty: "Vous n'avez aucune réservation à venir." },
  { id: 'past', param: 'passees', label: 'Passées', empty: 'Aucune réservation passée pour le moment.' },
  { id: 'cancelled', param: 'annulees', label: 'Annulées', empty: 'Aucune réservation annulée.' },
]

export function tabPath(tab: Tab): string {
  const param = TABS.find((item) => item.id === tab)?.param
  return withQuery('/reservations', { onglet: tab === 'upcoming' ? undefined : param })
}


function formatDateTime(iso: string): string {
  const moment = new Date(iso)
  const time = moment.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  return `${moment.toLocaleDateString('fr-FR')} à ${time}`
}


function BookingItem({ booking, back, children }: { booking: Booking; back: string; children?: ReactNode }) {
  const day = parseIsoDate(booking.date)
  return (
    <li className="booking-item">
      <div className="booking-day" aria-hidden="true">
        <span className="booking-day-number">{day.getDate()}</span>
        <span className="booking-day-month">{day.toLocaleDateString('fr-FR', { month: 'short' })}</span>
      </div>
      <div className="booking-body">
        <div className="booking-head">
          <h3>
            <Link to={planningPath(booking.room.id, { date: booking.date, back })}>Salle {booking.room.code}</Link>
          </h3>
          <span className="booking-badges">
            {booking.series_id && <span className="badge badge-info">Série hebdomadaire</span>}
            <span className={BOOKING_STATUS_BADGES[booking.status]}>{BOOKING_STATUS_LABELS[booking.status]}</span>
          </span>
        </div>
        <ul className="booking-meta">
          <li>
            <CalendarIcon />
            {formatLongDate(booking.date)}
          </li>
          <li>
            <ClockIcon />
            {shortTime(booking.start)} – {shortTime(booking.end)}
          </li>
          <li>
            <MapPinIcon />
            {booking.room.building}
          </li>
          <li>
            <UsersIcon />
            {booking.participants} participant{booking.participants > 1 ? 's' : ''}
          </li>
        </ul>
        <p className="booking-purpose">{booking.purpose}</p>
        {booking.status === 'en_attente' && booking.approval_reason && (
          <p className="booking-approval">
            En attente de validation par le gestionnaire des salles : {booking.approval_reason}
          </p>
        )}
        {booking.status === 'refusee' && (
          <p className="booking-cancelled">
            Refusée{booking.decided_at ? ` le ${formatDateTime(booking.decided_at)}` : ''}
            {booking.decision_reason ? ` · Motif : ${booking.decision_reason}` : ''}
          </p>
        )}
        {booking.check_in_until && (
          <p className="booking-approval">
            Présence à confirmer entre {shortTime(booking.start)} et {shortTime(booking.check_in_until)}, sinon la salle
            est libérée.
          </p>
        )}
        {booking.checked_in_at && (
          <p className="booking-cancelled">Présence confirmée le {formatDateTime(booking.checked_in_at)}</p>
        )}
        {booking.cancelled_at && (
          <p className="booking-cancelled">
            Annulée le {formatDateTime(booking.cancelled_at)}
            {booking.cancel_reason ? ` · Motif : ${booking.cancel_reason}` : ''}
          </p>
        )}
        {children && <div className="booking-actions">{children}</div>}
      </div>
    </li>
  )
}

export default function MyBookingsPage({ session, location }: Props) {
  const tab = TABS.find((item) => item.param === location.query.get('onglet'))?.id ?? 'upcoming'
  const [bookings, setBookings] = useState<MyBookings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cancelling, setCancelling] = useState<Booking | null>(null)
  const [editing, setEditing] = useState<Booking | null>(null)
  const [cancellingSeries, setCancellingSeries] = useState<Booking | null>(null) 
  const [seriesBusy, setSeriesBusy] = useState(false)
  const [checkingIn, setCheckingIn] = useState<number | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({})

  const load = useCallback(() => {
    return fetchMyBookings(session)
      .then((result) => {
        setBookings(result)
        setError(null)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [session])

  useEffect(() => {
    load()
    const timer = window.setInterval(load, REFRESH_MS)
    return () => window.clearInterval(timer)
  }, [load])

  async function handleCheckIn(booking: Booking) {
    setCheckingIn(booking.id)
    setMessage(null)
    try {
      await checkInBooking(session, booking.id)
      setMessage(`Présence confirmée : la salle ${booking.room.code} est à vous jusqu'à ${shortTime(booking.end)}.`)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setCheckingIn(null)
    }
  }

  function handleCancelled(booking: Booking) {
    setCancelling(null)
    setMessage(
      `Réservation annulée : salle ${booking.room.code}, ${formatLongDate(booking.date)}, ` +
        `${shortTime(booking.start)} – ${shortTime(booking.end)}. Le créneau est de nouveau libre.`,
    )
    load()
  }

  function handleEdited(booking: Booking) {
    setEditing(null)
    setMessage(
      `Réservation modifiée : salle ${booking.room.code}, ${formatLongDate(booking.date)}, ` +
        `${shortTime(booking.start)} – ${shortTime(booking.end)}.`,
    )
    load()
  }


  function upcomingActions(booking: Booking) {
    return (
      <>
        {booking.can_check_in && (
          <button
            type="button"
            className="button-primary booking-check-in"
            onClick={() => handleCheckIn(booking)}
            disabled={checkingIn === booking.id}
          >
            <CheckIcon />
            {checkingIn === booking.id ? 'Confirmation…' : 'Confirmer ma présence'}
          </button>
        )}
        {booking.can_edit && (
          <button
            type="button"
            className="button-secondary booking-edit"
            onClick={() => {
              setMessage(null)
              setEditing(booking)
            }}
          >
            <PencilIcon />
            Modifier
          </button>
        )}
        <button
          type="button"
          className="button-secondary booking-cancel"
          disabled={!booking.can_cancel}
          aria-describedby={booking.can_cancel ? undefined : `cancel-why-${booking.id}`}
          onClick={() => {
            setMessage(null)
            setCancelling(booking)
          }}
        >
          <CloseIcon />
          Annuler
        </button>
        {booking.series_id && (
          <button
            type="button"
            className="button-secondary"
            onClick={() => {
              setMessage(null)
              setCancellingSeries(booking)
            }}
          >
            <CloseIcon />
            Annuler la série
          </button>
        )}
        {!booking.can_cancel && booking.cancel_refusal && (
          <span id={`cancel-why-${booking.id}`} className="booking-action-hint">
            {booking.cancel_refusal}
          </span>
        )}
      </>
    )
  }


  async function confirmCancelSeries(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!cancellingSeries?.series_id) return
    setSeriesBusy(true)
    try {
      const count = await cancelSeries(session, cancellingSeries.series_id)
      setMessage(
        count === 0
          ? 'Aucune séance de cette série ne peut plus être annulée.'
          : `Série annulée : ${count} séance${count > 1 ? 's' : ''} à venir annulée${count > 1 ? 's' : ''}. Les créneaux sont libres.`,
      )
      setCancellingSeries(null)
      load()
    } catch (err) {
      setError(errorMessage(err))
      setCancellingSeries(null)
    } finally {
      setSeriesBusy(false)
    }
  }

  function select(next: Tab, focus = false) {
    navigate(tabPath(next), { replace: true })
    if (focus) tabRefs.current[next]?.focus()
  }

  
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = TABS.length - 1
    const target =
      event.key === 'ArrowRight' ? (index === last ? 0 : index + 1)
      : event.key === 'ArrowLeft' ? (index === 0 ? last : index - 1)
      : event.key === 'Home' ? 0
      : event.key === 'End' ? last
      : null
    if (target === null) return
    event.preventDefault()
    select(TABS[target].id, true)
  }

  const current = TABS.find((item) => item.id === tab) ?? TABS[0]
  const list = bookings ? bookings[tab] : []
  const back = tabPath(tab)

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Mes réservations</h1>
          <p>Retrouvez où et quand vous avez une salle : réservations à venir, passées et annulées.</p>
        </div>
        <Link to="/salles" className="button-primary booking-cta">
          <SearchIcon />
          Réserver une salle
        </Link>
      </header>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="notice notice-success booking-message" role="status">
          {message}
        </p>
      )}

      <div className="booking-tabs" role="tablist" aria-label="Mes réservations">
        {TABS.map((item, index) => (
          <button
            key={item.id}
            ref={(element) => {
              tabRefs.current[item.id] = element
            }}
            type="button"
            role="tab"
            id={`tab-${item.id}`}
            aria-selected={item.id === tab}
            aria-controls="booking-panel"
            tabIndex={item.id === tab ? 0 : -1}
            className={item.id === tab ? 'booking-tab is-active' : 'booking-tab'}
            onClick={() => select(item.id)}
            onKeyDown={(event) => handleKeyDown(event, index)}
          >
            {item.label}
            {bookings && <span className="booking-tab-count">{bookings[item.id].length}</span>}
          </button>
        ))}
      </div>

      <section id="booking-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="booking-panel">
        {bookings === null && !error && <p className="loading">Chargement de vos réservations…</p>}

        {bookings !== null && list.length === 0 && (
          <div className="empty-state">
            <CalendarCheckIcon className="empty-icon" />
            <p>{current.empty}</p>
            {tab === 'upcoming' && (
              <Link to="/salles" className="button-secondary">
                Trouver une salle libre
              </Link>
            )}
          </div>
        )}

        {list.length > 0 && (
          <ul className="booking-list">
            {list.map((booking) => (
              <BookingItem key={booking.id} booking={booking} back={back}>
                {tab === 'upcoming' && upcomingActions(booking)}
              </BookingItem>
            ))}
          </ul>
        )}
      </section>

      {tab === 'upcoming' && <WaitlistPanel session={session} />}

      {editing && (
        <BookingDialog session={session} booking={editing} onClose={() => setEditing(null)} onBooked={handleEdited} />
      )}

      {cancellingSeries && (
        <Dialog
          open
          size="small"
          title="Annuler toute la série ?"
          description={`Salle ${cancellingSeries.room.code} : ${
            bookings?.upcoming.filter((item) => item.series_id === cancellingSeries.series_id).length ?? 0
          } séance(s) à venir seront annulées, sauf celles qui commencent dans moins de 2 h. Les séances passées restent dans l'historique.`}
          onClose={() => setCancellingSeries(null)}
          onSubmit={confirmCancelSeries}
          footer={
            <>
              <button type="button" className="button-secondary" onClick={() => setCancellingSeries(null)}>
                Garder la série
              </button>
              <button type="submit" className="button-danger" disabled={seriesBusy} data-autofocus>
                {seriesBusy ? 'Annulation…' : 'Annuler la série'}
              </button>
            </>
          }
        />
      )}

      {cancelling && (
        <CancelBookingDialog
          session={session}
          target={{
            id: cancelling.id,
            roomCode: cancelling.room.code,
            date: cancelling.date,
            start: cancelling.start,
            end: cancelling.end,
          }}
          onClose={() => setCancelling(null)}
          onCancelled={handleCancelled}
        />
      )}
    </>
  )
}
