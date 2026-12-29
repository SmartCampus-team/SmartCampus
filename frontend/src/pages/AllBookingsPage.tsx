import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  BOOKING_STATUS_BADGES,
  BOOKING_STATUS_LABELS,
  BOOKINGS_PAGE_SIZE,
  fetchAllBookings,
  type BookingListFilters,
  type BookingPage,
  type BookingStatus,
} from '../api/bookings'
import { errorMessage } from '../api/client'
import { exportBookings } from '../api/exports'
import { fetchRooms, type Room } from '../api/rooms'
import { ROLE_LABELS, type Session } from '../auth/session'
import ExportButton from '../components/ExportButton'
import { CalendarCheckIcon, ChevronLeftIcon, ChevronRightIcon, SearchIcon } from '../components/icons'
import { formatShortDay, isoDate, isValidIsoDate, shortTime } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import { planningPath } from './RoomPlanningPage'
import './AllBookingsPage.css'

export const ALL_BOOKINGS_PATH = '/gestion/reservations'

type StatusFilter = 'reservees' | 'toutes' | BookingStatus

interface Form {
  from: string
  to: string
  room: string
  holder: string
  status: StatusFilter
}

const STATUSES = Object.keys(BOOKING_STATUS_LABELS) as BookingStatus[]

function formFromQuery(query: URLSearchParams): Form {
  const from = query.get('du')
  const to = query.get('au')
  const room = query.get('salle') ?? ''
  const status = query.get('statut') ?? ''
  return {
    from: from === 'debut' ? '' : isValidIsoDate(from) ? from : isoDate(new Date()),
    to: isValidIsoDate(to) ? to : '',
    room: /^\d+$/.test(room) ? room : '',
    holder: query.get('titulaire') ?? '',
    status: status === 'toutes' || (STATUSES as string[]).includes(status) ? (status as StatusFilter) : 'reservees',
  }
}

function listPath(form: Form, page = 1): string {
  return withQuery(ALL_BOOKINGS_PATH, {
    du: form.from === '' ? 'debut' : form.from === isoDate(new Date()) ? undefined : form.from,
    au: form.to,
    salle: form.room,
    titulaire: form.holder.trim(),
    statut: form.status === 'reservees' ? undefined : form.status,
    page: page > 1 ? page : undefined,
  })
}

function toFilters(form: Form): BookingListFilters {
  return {
    date_from: form.from,
    date_to: form.to,
    room_id: form.room,
    holder: form.holder,
    statuses:
      form.status === 'reservees' ? ['confirmee', 'en_attente'] : form.status === 'toutes' ? [] : [form.status],
  }
}

export default function AllBookingsPage({ session, location }: { session: Session; location: Location }) {
  const applied = useMemo(() => formFromQuery(location.query), [location.query])
  const page = Math.max(1, Number(location.query.get('page')) || 1)
  const [form, setForm] = useState(applied)
  const [rooms, setRooms] = useState<Room[]>([])
  const [result, setResult] = useState<BookingPage | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => setForm(applied), [applied])

  useEffect(() => {
    fetchRooms(session, { includeArchived: true })
      .then(setRooms)
      .catch(() => setRooms([]))
  }, [session])

  useEffect(() => {
    let active = true
    fetchAllBookings(session, toFilters(applied), page)
      .then((data) => {
        if (!active) return
        setResult(data)
        setError(null)
      })
      .catch((err) => active && setError(errorMessage(err)))
    return () => {
      active = false
    }
  }, [session, applied, page])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (form.from && form.to && form.from > form.to) {
      setError('La date « Du » doit précéder la date « Au ».')
      return
    }
    navigate(listPath(form), { replace: true })
  }

  const pages = result ? Math.max(1, Math.ceil(result.total / BOOKINGS_PAGE_SIZE)) : 1
  const here = listPath(applied, page)

  return (
    <>
      <Link to="/gestion/salles" className="back-link">
        <ChevronLeftIcon />
        Retour à la gestion des salles
      </Link>
      <header className="page-head">
        <div>
          <h1>Salles réservées</h1>
          <p>Quelles salles sont réservées, sur quel créneau et par qui.</p>
        </div>
      </header>

      <form
        className="panel all-bookings-filters"
        onSubmit={handleSubmit}
        role="search"
        aria-label="Filtrer les réservations"
      >
        <div className="field">
          <label htmlFor="bookings-from">Du</label>
          <input
            id="bookings-from"
            className="input"
            type="date"
            value={form.from}
            onChange={(event) => setForm({ ...form, from: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="bookings-to">Au</label>
          <input
            id="bookings-to"
            className="input"
            type="date"
            value={form.to}
            onChange={(event) => setForm({ ...form, to: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="bookings-room">Salle</label>
          <select
            id="bookings-room"
            className="select"
            value={form.room}
            onChange={(event) => setForm({ ...form, room: event.target.value })}
          >
            <option value="">Toutes les salles</option>
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.code}
                {room.status === 'archivee' ? ' (archivée)' : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="bookings-holder">Réservée par</label>
          <input
            id="bookings-holder"
            className="input"
            value={form.holder}
            maxLength={120}
            placeholder="Nom ou e-mail"
            onChange={(event) => setForm({ ...form, holder: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="bookings-status">Statut</label>
          <select
            id="bookings-status"
            className="select"
            value={form.status}
            onChange={(event) => setForm({ ...form, status: event.target.value as StatusFilter })}
          >
            <option value="reservees">Confirmées et en attente</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {BOOKING_STATUS_LABELS[status]}
              </option>
            ))}
            <option value="toutes">Tous les statuts</option>
          </select>
        </div>
        <div className="all-bookings-actions">
          <button type="submit" className="button-primary">
            <SearchIcon />
            Rechercher
          </button>
          {here !== ALL_BOOKINGS_PATH && (
            <Link to={ALL_BOOKINGS_PATH} className="button-secondary">
              Effacer
            </Link>
          )}
        </div>
      </form>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {result === null && !error && <p className="loading">Chargement des réservations…</p>}

      {result !== null && result.total === 0 && (
        <div className="empty-state">
          <CalendarCheckIcon className="empty-icon" />
          <p>Aucune réservation ne correspond à ces critères.</p>
        </div>
      )}

      {result !== null && result.total > 0 && (
        <section aria-labelledby="bookings-total">
          <div className="all-bookings-head">
            <h2 id="bookings-total">
              {result.total} réservation{result.total > 1 ? 's' : ''}
              {pages > 1 && ` · page ${page} sur ${pages}`}
            </h2>
            <ExportButton onExport={() => exportBookings(session, toFilters(applied))} onError={setError} />
          </div>
          <div className="table-wrap">
            <table className="data-table all-bookings-table">
              <thead>
                <tr>
                  <th scope="col">Salle</th>
                  <th scope="col">Créneau</th>
                  <th scope="col">Réservée par</th>
                  <th scope="col">Motif</th>
                  <th scope="col">Statut</th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((booking) => (
                  <tr key={booking.id}>
                    <td className="cell-strong">
                      <Link to={planningPath(booking.room.id, { date: booking.date, back: here })}>
                        {booking.room.code}
                      </Link>
                      <span className="cell-muted all-bookings-sub">{booking.room.building}</span>
                    </td>
                    <td className="all-bookings-slot">
                      {formatShortDay(booking.date)} {booking.date.slice(0, 4)}
                      <span className="cell-muted all-bookings-sub">
                        {shortTime(booking.start)} – {shortTime(booking.end)}
                      </span>
                    </td>
                    <td>
                      {booking.holder.full_name} ({ROLE_LABELS[booking.holder.role].toLowerCase()})
                      <span className="cell-muted all-bookings-sub">{booking.holder.email}</span>
                    </td>
                    <td className="all-bookings-purpose">
                      {booking.purpose}
                      <span className="cell-muted all-bookings-sub">
                        {booking.participants} participant{booking.participants > 1 ? 's' : ''}
                      </span>
                    </td>
                    <td>
                      <span className={BOOKING_STATUS_BADGES[booking.status]}>
                        {BOOKING_STATUS_LABELS[booking.status]}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {pages > 1 && (
            <nav className="all-bookings-pager" aria-label="Pages">
              {page > 1 ? (
                <Link to={listPath(applied, page - 1)} className="button-secondary">
                  <ChevronLeftIcon />
                  Précédente
                </Link>
              ) : (
                <span />
              )}
              <span>
                Page {page} sur {pages}
              </span>
              {page < pages ? (
                <Link to={listPath(applied, page + 1)} className="button-secondary">
                  Suivante
                  <ChevronRightIcon />
                </Link>
              ) : (
                <span />
              )}
            </nav>
          )}
        </section>
      )}
    </>
  )
}
