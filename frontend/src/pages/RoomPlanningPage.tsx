

import { useEffect, useMemo, useState, type CSSProperties } from 'react'
import type { BlockingCreated } from '../api/blockings'
import { bookingCreatedTitle, canBook, seriesText, type Booking, type SeriesSummary } from '../api/bookings'
import { ApiError, errorMessage } from '../api/client'
import { fetchPlanning, type Planning, type PlanningEntry, type PlanningView } from '../api/planning'
import { ROOM_STATUS_LABELS, ROOM_TYPE_LABELS } from '../api/rooms'
import type { Session } from '../auth/session'
import {
  AlertIcon,
  CalendarCheckIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  LockIcon,
  MapPinIcon,
  SettingsIcon,
  UsersIcon,
} from '../components/icons'
import {
  addDays,
  defaultSlot,
  formatLongDate,
  formatShortDay,
  fromMinutes,
  isoDate,
  isOpenDay,
  isValidIsoDate,
  nextOpenDay,
  parseIsoDate,
  shortTime,
  toMinutes,
} from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import BlockingDialog, { formatMoment } from './BlockingDialog'
import BookingDialog, { type BookingDraft } from './BookingDialog'
import CancelBookingDialog from './CancelBookingDialog'
import { REPORT_INCIDENT_PATH } from './ReportIncidentPage'
import CheckInBanner from './CheckInBanner'
import JoinWaitlistDialog from './JoinWaitlistDialog'
import RoomServiceDialog from './RoomServiceDialog'
import StatusPage from './StatusPage'
import './RoomPlanningPage.css'

interface Props {
  session: Session
  roomId: number
  location: Location
}

const VIEW_PARAM: Record<PlanningView, string> = { day: 'jour', week: 'semaine' }


export function planningPath(roomId: number, options: { date?: string; view?: PlanningView; back?: string } = {}) {
  return withQuery(`/salles/${roomId}`, {
    date: options.date,
    vue: options.view ? VIEW_PARAM[options.view] : undefined,
    retour: options.back,
  })
}

function weekTitle(days: string[]): string {
  const first = parseIsoDate(days[0])
  const last = parseIsoDate(days[days.length - 1])
  const end = last.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
  const start =
    first.getMonth() === last.getMonth()
      ? String(first.getDate())
      : first.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
  return `Semaine du ${start} au ${end}`
}

function stepDay(date: string, direction: 1 | -1): string {
  const next = addDays(date, direction)
  return isOpenDay(next) ? next : addDays(next, direction)
}


function draftFor(date: string, today: string): BookingDraft {
  if (date <= today) return defaultSlot()
  return { date: nextOpenDay(date), start: '10:00', end: '11:00' }
}

function entryClass(entry: PlanningEntry): string {
  const classes = ['planning-entry']
  if (entry.kind === 'blocage') classes.push('is-blocage')
  else if (entry.status === 'en_attente') classes.push('is-attente')
  else if (entry.status === 'terminee') classes.push('is-termine')
  else classes.push('is-reserve')
  if (entry.mine) classes.push('is-mine')
  return classes.join(' ')
}


function nowKey(): string {
  const now = new Date()
  return `${isoDate(now)}T${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

function entryText(entry: PlanningEntry): string {
  const parts = [`${shortTime(entry.start)} – ${shortTime(entry.end)}`, entry.label]
  if (entry.detail) parts.push(entry.detail)
  if (entry.holder_name) parts.push(entry.holder_name)
  return parts.join(' · ')
}

export default function RoomPlanningPage({ session, roomId, location }: Props) {
  const today = isoDate(new Date())
  const date = isValidIsoDate(location.query.get('date')) ? (location.query.get('date') as string) : today
  const view: PlanningView = location.query.get('vue') === 'semaine' ? 'week' : 'day'
  const back = location.query.get('retour')
  const backTo =
    back && ['/salles', '/gestion/salles', '/gestion/reservations', '/reservations'].some((prefix) => back.startsWith(prefix)) ? back : '/salles'

  const [planning, setPlanning] = useState<Planning | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notFound, setNotFound] = useState(false)
  const [loading, setLoading] = useState(true)
  // Réservation depuis le planning (SC-25)
  const [bookingOpen, setBookingOpen] = useState(false)
  const [confirmation, setConfirmation] = useState<Booking | null>(null)
  const [series, setSeries] = useState<SeriesSummary | null>(null) // série hebdomadaire créée (SC-52)
  const [reloadKey, setReloadKey] = useState(0)
  // Annulation par le gestionnaire (SC-29)
  const [cancelling, setCancelling] = useState<PlanningEntry | null>(null)
  const [cancelMessage, setCancelMessage] = useState<string | null>(null)
  const isManager = session.user.role === 'gestionnaire'
  const [blockingOpen, setBlockingOpen] = useState(false)
  const [serviceOpen, setServiceOpen] = useState(false) // mise hors service (SC-53)
  const [waitingFor, setWaitingFor] = useState<PlanningEntry | null>(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    fetchPlanning(session, roomId, date, view)
      .then((result) => active && setPlanning(result))
      .catch((err) => {
        if (!active) return
        if (err instanceof ApiError && err.status === 404) setNotFound(true)
        else setError(errorMessage(err))
      })
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [session, roomId, date, view, reloadKey])

  function go(nextDate: string, nextView: PlanningView = view) {
    navigate(withQuery(`/salles/${roomId}`, { date: nextDate, vue: VIEW_PARAM[nextView], retour: back }), {
      replace: true,
    })
  }

  
  const rows = useMemo(() => {
    if (!planning) return []
    const opening = toMinutes(planning.opening)
    const count = (toMinutes(planning.closing) - opening) / planning.slot_minutes
    return Array.from({ length: count }, (_, index) => opening + index * planning.slot_minutes)
  }, [planning])

  if (notFound) {
    return <StatusPage title="Salle introuvable" message="Cette salle n'existe pas ou a été archivée." />
  }

  const room = planning?.room
  const days = planning?.days ?? []
  const bookable = !!room && canBook(session.user.role) && room.status === 'active'
  // SC-55 : l'étudiant et l'enseignant signalent une panne, même dans une salle hors service
  const canReport = !!room && canBook(session.user.role) && room.status !== 'archivee'


  function canManagerCancel(entry: PlanningEntry, now: string): boolean {
    return (
      isManager &&
      entry.kind === 'reservation' &&
      (entry.status === 'confirmee' || entry.status === 'en_attente') &&
      `${entry.day}T${shortTime(entry.end)}` > now
    )
  }

  function canWait(entry: PlanningEntry, now: string): boolean {
    return (
      bookable &&
      (room.room_type !== 'amphitheatre' || session.user.role === 'enseignant') &&
      entry.kind === 'reservation' &&
      !entry.mine &&
      (entry.status === 'confirmee' || entry.status === 'en_attente') &&
      `${entry.day}T${shortTime(entry.end)}` > now
    )
  }

  function handleCancelled(booking: Booking) {
    setCancelling(null)
    setCancelMessage(
      `Réservation annulée : ${formatLongDate(booking.date)}, ${shortTime(booking.start)} – ${shortTime(booking.end)}. ` +
        'Le créneau est de nouveau libre.',
    )
    setReloadKey((key) => key + 1)
  }

  function handleBlocked(created: BlockingCreated) {
    setBlockingOpen(false)
    const count = created.cancelled_bookings
    setCancelMessage(
      `Salle bloquée du ${formatMoment(created.start_date, created.start_time)} au ` +
        `${formatMoment(created.end_date, created.end_time)} : ${created.reason}. ` +
        (count === 0 ? 'Aucune réservation à annuler.' : `${count} réservation${count > 1 ? 's' : ''} annulée${count > 1 ? 's' : ''}.`),
    )
    setReloadKey((key) => key + 1)
  }

  function handleBooked(created: Booking, createdSeries?: SeriesSummary) {
    setBookingOpen(false)
    setConfirmation(created)
    setSeries(createdSeries ?? null)
    if (created.date !== date) go(created.date)
    setReloadKey((key) => key + 1)
  }
  const title = days.length === 0 ? '' : view === 'week' ? weekTitle(days) : formatLongDate(days[0])

  function rowOf(time: string): number {
    if (!planning) return 0
    const opening = toMinutes(planning.opening)
    const minutes = Math.min(Math.max(toMinutes(time), opening), toMinutes(planning.closing))
    return (minutes - opening) / planning.slot_minutes + 2 // ligne 1 : en-têtes des jours
  }

  return (
    <>
      <Link to={backTo} className="back-link">
        <ChevronLeftIcon />
        {backTo.startsWith('/gestion/reservations')
          ? 'Retour aux salles réservées'
          : backTo.startsWith('/gestion')
          ? 'Retour à la gestion des salles'
          : backTo.startsWith('/reservations')
            ? 'Retour à mes réservations'
            : 'Retour aux salles'}
      </Link>

      <header className="page-head">
        <div>
          <h1>{room ? `Salle ${room.code}` : 'Planning de la salle'}</h1>
          {room && (
            <ul className="room-meta planning-room-meta">
              <li>
                <span className="badge badge-info">{ROOM_TYPE_LABELS[room.room_type]}</span>
              </li>
              <li>
                <MapPinIcon />
                {room.building}
              </li>
              <li>
                <UsersIcon />
                {room.capacity} places
              </li>
            </ul>
          )}
        </div>
        {canReport && (
          <div className="planning-manager-actions">
            <Link to={withQuery(REPORT_INCIDENT_PATH, { salle: room.id })} className="button-secondary">
              <AlertIcon />
              Signaler un incident
            </Link>
            {bookable && (room.room_type !== 'amphitheatre' || session.user.role === 'enseignant') && (
              <button
                type="button"
                className="button-primary"
                onClick={() => {
                  setConfirmation(null)
                  setBookingOpen(true)
                }}
              >
                <CalendarCheckIcon />
                {room.room_type === 'amphitheatre' ? 'Demander un créneau' : 'Réserver un créneau'}
              </button>
            )}
          </div>
        )}
        {isManager && room && room.status !== 'archivee' && (
          <div className="planning-manager-actions">
            <button
              type="button"
              className="button-secondary"
              onClick={() => {
                setCancelMessage(null)
                setBlockingOpen(true)
              }}
            >
              <LockIcon />
              Bloquer la salle
            </button>
            <button
              type="button"
              className="button-secondary"
              onClick={() => {
                setCancelMessage(null)
                setServiceOpen(true)
              }}
            >
              <SettingsIcon />
              {room.status === 'active' ? 'Mettre hors service' : 'Remettre en service'}
            </button>
          </div>
        )}
        {bookable && room.room_type === 'amphitheatre' && (
          <p className="planning-book-note">
            {session.user.role === 'enseignant'
              ? 'Un amphithéâtre se réserve sur demande : le gestionnaire des salles la valide ou la refuse.'
              : 'Un amphithéâtre se demande par un enseignant, puis le gestionnaire des salles valide la demande.'}
          </p>
        )}
      </header>

      {canBook(session.user.role) && (
        <CheckInBanner session={session} roomId={roomId} onCheckedIn={() => setReloadKey((key) => key + 1)} />
      )}

      {confirmation && (
        <p className="notice notice-success planning-status" role="status">
          <span>
            {bookingCreatedTitle(confirmation)} : salle {confirmation.room.code}, {formatLongDate(confirmation.date)}, {shortTime(confirmation.start)} –{' '}
            {shortTime(confirmation.end)}, « {confirmation.purpose} ».{' '}
            {confirmation.approval_reason && `En attente de validation (${confirmation.approval_reason}). `}
            {series && seriesText(series)}
            <Link to="/reservations">Voir mes réservations</Link>
          </span>
        </p>
      )}

      {room && room.status !== 'active' && (
        <p className="notice notice-info planning-status" role="status">
          {room.status === 'archivee'
            ? 'Salle archivée : son planning reste consultable pour retrouver ses réservations passées.'
            : `Salle ${ROOM_STATUS_LABELS[room.status].toLowerCase()} : elle ne peut pas être réservée pour le moment.`}
          {room.status === 'hors_service' && room.status_reason
            ? ` Motif : ${room.status_reason}`
            : room.description
              ? ` ${room.description}`
              : ''}
        </p>
      )}

      {cancelMessage && (
        <p className="notice notice-success planning-status" role="status">
          {cancelMessage}
        </p>
      )}

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}

      <section className="panel planning" aria-labelledby="planning-title" aria-busy={loading}>
        <div className="planning-toolbar">
          <div className="planning-nav">
            <button
              type="button"
              className="icon-button"
              onClick={() => go(view === 'day' ? stepDay(date, -1) : addDays(date, -7))}
              aria-label={view === 'week' ? 'Semaine précédente' : 'Jour précédent'}
            >
              <ChevronLeftIcon />
            </button>
            <button type="button" className="button-secondary" onClick={() => go(today)}>
              Aujourd'hui
            </button>
            <button
              type="button"
              className="icon-button"
              onClick={() => go(view === 'day' ? stepDay(date, 1) : addDays(date, 7))}
              aria-label={view === 'week' ? 'Semaine suivante' : 'Jour suivant'}
            >
              <ChevronRightIcon />
            </button>
            <h2 id="planning-title">{title || 'Planning'}</h2>
          </div>

          <div className="planning-controls">
            <label htmlFor="planning-date" className="visually-hidden">
              Aller à la date
            </label>
            <input
              id="planning-date"
              className="input planning-date"
              type="date"
              value={date}
              onChange={(event) => isValidIsoDate(event.target.value) && go(event.target.value)}
            />
            <div className="segmented" role="group" aria-label="Affichage">
              <button type="button" aria-pressed={view === 'day'} onClick={() => go(date, 'day')}>
                Jour
              </button>
              <button type="button" aria-pressed={view === 'week'} onClick={() => go(date, 'week')}>
                Semaine
              </button>
            </div>
          </div>
        </div>

        <ul className="planning-legend" aria-label="Légende">
          <li>
            <span className="legend-swatch is-free" />
            Libre
          </li>
          <li>
            <span className="legend-swatch is-reserve" />
            Réservé
          </li>
          <li>
            <span className="legend-swatch is-attente" />
            En attente de validation
          </li>
          <li>
            <span className="legend-swatch is-blocage" />
            Bloqué
          </li>
          <li>
            <span className="legend-swatch is-mine" />
            Ma réservation
          </li>
        </ul>

        {isManager && planning && planning.entries.some((entry) => canManagerCancel(entry, nowKey())) && (
          <p className="planning-hint">Cliquez sur une réservation pour l'annuler.</p>
        )}

        {planning && planning.entries.some((entry) => canWait(entry, nowKey())) && (
          <p className="planning-hint">Cliquez sur un créneau réservé pour vous inscrire en liste d'attente.</p>
        )}

        {view === 'day' && !isOpenDay(date) && (
          <p className="notice notice-info" role="status">
            Le campus est fermé le dimanche.
          </p>
        )}

        {planning && (
          <div className="planning-scroll">
            <div
              className={view === 'day' ? 'planning-grid is-day' : 'planning-grid'}
              style={{ '--days': days.length, '--rows': rows.length } as CSSProperties}
            >
              <div className="planning-corner" aria-hidden="true" />
              {days.map((day, index) => (
                <div
                  key={day}
                  className={day === today ? 'planning-day is-today' : 'planning-day'}
                  style={{ gridColumn: index + 2 }}
                >
                  {view === 'week' ? formatShortDay(day) : formatLongDate(day)}
                  {day === today && <span className="visually-hidden"> (aujourd'hui)</span>}
                </div>
              ))}

              {rows.map((minutes, row) => (
                <div
                  key={`t${minutes}`}
                  className={minutes % 60 === 0 ? 'planning-time is-hour' : 'planning-time'}
                  style={{ gridRow: row + 2 }}
                  aria-hidden="true"
                >
                  {fromMinutes(minutes)}
                </div>
              ))}

              {days.map((day, column) =>
                rows.map((minutes, row) => (
                  <div
                    key={`${day}-${minutes}`}
                    className={minutes % 60 === 0 ? 'planning-cell is-hour' : 'planning-cell'}
                    style={{ gridColumn: column + 2, gridRow: row + 2 }}
                    aria-hidden="true"
                  />
                )),
              )}

              {planning.entries.map((entry) => {
                const column = days.indexOf(entry.day)
                if (column === -1) return null
                const key = `${entry.kind}-${entry.id}-${entry.day}`
                const style = { gridColumn: column + 2, gridRow: `${rowOf(entry.start)} / ${rowOf(entry.end)}` }
                const content = (
                  <>
                    <span className="visually-hidden">{formatShortDay(entry.day)}, </span>
                    <strong>
                      {shortTime(entry.start)} – {shortTime(entry.end)}
                    </strong>
                    <span className="planning-entry-label">{entry.label}</span>
                    {entry.detail && <span className="planning-entry-detail">{entry.detail}</span>}
                    {entry.holder_name && <span className="planning-entry-detail">{entry.holder_name}</span>}
                  </>
                )
                if (canManagerCancel(entry, nowKey())) {
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`${entryClass(entry)} planning-entry-button`}
                      style={style}
                      title={`${entryText(entry)} — cliquer pour annuler`}
                      onClick={() => {
                        setCancelMessage(null)
                        setCancelling(entry)
                      }}
                    >
                      {content}
                      <span className="visually-hidden"> (annuler cette réservation)</span>
                    </button>
                  )
                }
                if (canWait(entry, nowKey())) {
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`${entryClass(entry)} planning-entry-button`}
                      style={style}
                      title={`${entryText(entry)} — cliquer pour s'inscrire en liste d'attente`}
                      onClick={() => {
                        setCancelMessage(null)
                        setWaitingFor(entry)
                      }}
                    >
                      {content}
                      <span className="visually-hidden"> (s'inscrire en liste d'attente)</span>
                    </button>
                  )
                }
                return (
                  <div key={key} className={entryClass(entry)} style={style} title={entryText(entry)}>
                    {content}
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {planning && planning.entries.length === 0 && (
          <p className="planning-empty">
            Aucune réservation ni blocage {view === 'week' ? 'cette semaine' : 'ce jour-là'} : la salle est libre de{' '}
            {shortTime(planning.opening)} à {shortTime(planning.closing)}.
          </p>
        )}
        {loading && !planning && <p className="loading">Chargement du planning…</p>}
      </section>

      {blockingOpen && room && (
        <BlockingDialog
          session={session}
          room={room}
          initialDate={date < today ? today : date}
          onClose={() => setBlockingOpen(false)}
          onBlocked={handleBlocked}
          onChanged={() => setReloadKey((key) => key + 1)}
        />
      )}

      {cancelling && room && (
        <CancelBookingDialog
          session={session}
          target={{
            id: cancelling.id,
            roomCode: room.code,
            date: cancelling.day,
            start: cancelling.start,
            end: cancelling.end,
            holderName: cancelling.holder_name,
          }}
          askReason
          onClose={() => setCancelling(null)}
          onCancelled={handleCancelled}
        />
      )}

      {waitingFor && room && (
        <JoinWaitlistDialog
          session={session}
          room={room}
          entry={waitingFor}
          onClose={() => setWaitingFor(null)}
          onJoined={(message) => {
            setWaitingFor(null)
            setCancelMessage(message)
          }}
        />
      )}

      {serviceOpen && room && (
        <RoomServiceDialog
          session={session}
          room={room}
          onClose={() => setServiceOpen(false)}
          onDone={(message) => {
            setServiceOpen(false)
            setCancelMessage(message)
            setReloadKey((key) => key + 1)
          }}
        />
      )}

      {bookingOpen && room && (
        <BookingDialog
          session={session}
          room={room}
          initial={draftFor(date, today)}
          onClose={() => setBookingOpen(false)}
          onBooked={handleBooked}
        />
      )}
    </>
  )
}
