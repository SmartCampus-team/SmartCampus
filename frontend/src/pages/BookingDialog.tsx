

import { useEffect, useState, type FormEvent } from 'react'
import {
  createBooking,
  createSeries,
  fetchConflict,
  fetchSemesterEnd,
  MAX_BOOKING_MINUTES,
  previewSeries,
  updateBooking,
  type Booking,
  type BookingConflict,
  type BookingRoom,
  type SeriesPreview,
  type SeriesSummary,
} from '../api/bookings'
import { ApiError, errorMessage } from '../api/client'
import { fetchRooms, ROOM_TYPE_LABELS, type Room } from '../api/rooms'
import { joinWaitlist } from '../api/waitlist'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'
import {
  addDays,
  CLOSING,
  formatLongDate,
  isOpenDay,
  isValidIsoDate,
  OPENING,
  shortTime,
  STEP_MINUTES,
  timeOptions,
  toMinutes,
} from '../dates'
import ConflictPanel from './ConflictPanel'
import './BookingDialog.css'

export interface BookingDraft {
  date: string
  start: string
  end: string
  participants?: string
}

interface Props {
  session: Session
  room?: Room 
  booking?: Booking 
  initial?: BookingDraft 
  onClose: () => void
  onBooked: (booking: Booking, series?: SeriesSummary) => void 
}

interface FormState {
  date: string
  start: string
  end: string
  participants: string
  purpose: string
}

type Errors = Partial<Record<'date' | 'slot' | 'participants' | 'purpose' | 'until', string>>

const START_OPTIONS = timeOptions(OPENING, '19:30')
const END_OPTIONS = timeOptions('08:30', CLOSING)

/** 120 → « 2 h », 90 → « 1 h 30 ». */
export function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} min`
  return rest ? `${hours} h ${String(rest).padStart(2, '0')}` : `${hours} h`
}

function validate(form: FormState, capacity: number, maxMinutes: number): Errors {
  const errors: Errors = {}
  if (!isValidIsoDate(form.date)) errors.date = 'Choisissez une date.'
  else if (!isOpenDay(form.date)) errors.date = 'Le campus est fermé le dimanche.'

  const start = toMinutes(form.start)
  const end = toMinutes(form.end)
  if (start % STEP_MINUTES !== 0 || end % STEP_MINUTES !== 0) {
    errors.slot = `Les créneaux vont par pas de ${STEP_MINUTES} min.`
  } else if (end <= start) {
    errors.slot = "L'heure de fin doit être après l'heure de début."
  } else if (end - start > maxMinutes) {
    errors.slot = `Une réservation dure au plus ${formatDuration(maxMinutes)} pour votre rôle.`
  }

  const participants = Number(form.participants)
  if (!form.participants || !Number.isInteger(participants) || participants < 1) {
    errors.participants = 'Indiquez le nombre de participants.'
  } else if (participants > capacity) {
    errors.participants = `La salle compte ${capacity} places : choisissez une salle plus grande.`
  }

  if (form.purpose.trim().length < 3) errors.purpose = 'Indiquez le motif (3 caractères au moins).'
  return errors
}

function initialForm(booking?: Booking, initial?: BookingDraft): FormState {
  if (booking) {
    return {
      date: booking.date,
      start: shortTime(booking.start),
      end: shortTime(booking.end),
      participants: String(booking.participants),
      purpose: booking.purpose,
    }
  }
  return {
    date: initial?.date ?? '',
    start: initial?.start ?? '10:00',
    end: initial?.end ?? '11:00',
    participants: initial?.participants ?? '',
    purpose: '',
  }
}

export default function BookingDialog({ session, room, booking, initial, onClose, onBooked }: Props) {
  const maxMinutes = MAX_BOOKING_MINUTES[session.user.role] ?? 0
  const [form, setForm] = useState<FormState>(() => initialForm(booking, initial))
 
  const [rooms, setRooms] = useState<Room[]>([])
  const [roomId, setRoomId] = useState<number>(booking?.room.id ?? room?.id ?? 0)

  useEffect(() => {
    if (!booking) return
    fetchRooms(session)
      .then((list) => setRooms(list.filter((item) => item.status === 'active' && item.room_type !== 'amphitheatre')))
      .catch(() => setRooms([]))
  }, [session, booking])

  const [otherRoom, setOtherRoom] = useState<BookingRoom | null>(null)
  const [conflict, setConflict] = useState<BookingConflict | null>(null)
  const [waiting, setWaiting] = useState<'idle' | 'busy' | 'done'>('idle')

  const chosen =
    (otherRoom?.id === roomId ? otherRoom : null) ??
    (room?.id === roomId ? room : null) ??
    rooms.find((item) => item.id === roomId) ??
    booking?.room
  const capacity = chosen?.capacity ?? 0
  const [errors, setErrors] = useState<Errors>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  
  const canRepeat = !booking && session.user.role === 'enseignant'
  const [repeat, setRepeat] = useState(false)
  const [until, setUntil] = useState('')
  const [semesterEnd, setSemesterEnd] = useState<string | null>(null)
  const [preview, setPreview] = useState<SeriesPreview | null>(null)

  useEffect(() => {
    if (!repeat || semesterEnd) return
    fetchSemesterEnd(session)
      .then(setSemesterEnd)
      .catch(() => setSemesterEnd(null))
  }, [session, repeat, semesterEnd])

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }))
    if (key !== 'purpose') setConflict(null)
  }

  function chooseRoom(next: BookingRoom) {
    setOtherRoom(next)
    setRoomId(next.id)
    setConflict(null)
    setServerError(null)
  }

  function chooseSlot(date: string, start: string, end: string) {
    setForm((current) => ({ ...current, date, start: shortTime(start), end: shortTime(end) }))
    setConflict(null)
    setServerError(null)
  }

  async function explain(error: unknown) {
    setServerError(errorMessage(error))
    if (!(error instanceof ApiError) || error.status !== 409) return
    try {
      const found = await fetchConflict(session, input(), booking?.id)
      setWaiting('idle')
      if (found.conflict) setConflict(found)
    } catch {
      setConflict(null)
    }
  }

  async function wait() {
    setWaiting('busy')
    setServerError(null)
    try {
      await joinWaitlist(session, { room_id: roomId, date: form.date, start: form.start, end: form.end })
      setWaiting('done')
    } catch (error) {
      setServerError(errorMessage(error))
      setWaiting('idle')
    }
  }

  function input() {
    return {
      room_id: roomId,
      date: form.date,
      start: form.start,
      end: form.end,
      purpose: form.purpose.trim(),
      participants: Number(form.participants),
    }
  }

  function save(priority = false) {
    return booking
      ? updateBooking(session, booking.id, input(), priority)
      : createBooking(session, input(), priority)
  }

  async function takeRoom() {
    const found = validate(form, capacity, maxMinutes)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    setServerError(null)
    setBusy(true)
    try {
      onBooked(await save(true))
    } catch (error) {
      setConflict(null)
      await explain(error)
    } finally {
      setBusy(false)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (preview) {
      await confirmSeries()
      return
    }
    const found = validate(form, capacity, maxMinutes)
    if (repeat) {
      if (!isValidIsoDate(until)) found.until = 'Choisissez la date de la dernière séance.'
      else if (isValidIsoDate(form.date) && until < addDays(form.date, 7)) {
        found.until = 'La dernière séance est au moins une semaine après la première.'
      } else if (semesterEnd && until > semesterEnd) {
        found.until = `La série ne dépasse pas la fin du semestre, le ${formatLongDate(semesterEnd).toLowerCase()}.`
      }
    }
    setErrors(found)
    setServerError(null)
    setConflict(null)
    if (Object.keys(found).length > 0) return

    setBusy(true)
    try {
      if (repeat) setPreview(await previewSeries(session, { ...input(), until }))
      else onBooked(await save())
    } catch (error) {
      await explain(error)
    } finally {
      setBusy(false)
    }
  }


  async function confirmSeries() {
    setBusy(true)
    setServerError(null)
    try {
      const result = await createSeries(session, { ...input(), until })
      const last = result.created[result.created.length - 1]
      onBooked(result.created[0], { count: result.created.length, skipped: result.skipped.length, last: last.date })
    } catch (error) {
      setServerError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  if (preview) {
    return (
      <Dialog
        open
        title="Vérifier les séances de la série"
        description={
          preview.conflicts === 0
            ? `Les ${preview.free} séances peuvent être réservées.`
            : `${preview.free} séance${preview.free > 1 ? 's' : ''} libre${preview.free > 1 ? 's' : ''}, ${preview.conflicts} en conflit : la série sera créée sans ${preview.conflicts > 1 ? 'elles' : 'elle'}.`
        }
        onClose={onClose}
        onSubmit={handleSubmit}
        footer={
          <>
            <button type="button" className="button-secondary" onClick={() => setPreview(null)} disabled={busy}>
              Modifier
            </button>
            <button type="button" className="button-secondary" onClick={onClose} disabled={busy}>
              Abandonner
            </button>
            <button type="submit" className="button-primary" disabled={busy || preview.free === 0} data-autofocus>
              {busy
                ? 'Création…'
                : `Créer ${preview.free} réservation${preview.free > 1 ? 's' : ''}${preview.conflicts ? ' sans les conflits' : ''}`}
            </button>
          </>
        }
      >
        {preview.approval_reason && (
          <p className="notice notice-info">
            Chaque séance attendra la validation du gestionnaire des salles ({preview.approval_reason}).
          </p>
        )}
        <ol className="series-preview">
          {preview.occurrences.map((occurrence) => (
            <li key={occurrence.date} className={occurrence.priority ? 'is-priority' : occurrence.available ? 'is-free' : 'is-conflict'}>
              <span className="series-preview-date">
                {formatLongDate(occurrence.date)}, {shortTime(occurrence.start)} – {shortTime(occurrence.end)}
              </span>
              <span className="series-preview-state">
                {occurrence.priority
                  ? 'Réservée par un étudiant : vous êtes prioritaire, il sera prévenu'
                  : occurrence.available
                    ? 'Libre'
                    : occurrence.problem}
              </span>
            </li>
          ))}
        </ol>
        {serverError && (
          <p className="notice notice-error" role="alert">
            {serverError}
          </p>
        )}
      </Dialog>
    )
  }

  return (
    <Dialog
      open
      title={booking ? 'Modifier la réservation' : `Réserver la salle ${chosen?.code ?? ''}`}
      description={
        booking
          ? `Changez le créneau ou la salle. Si la modification est refusée, la réservation d'origine reste inchangée. Durée maximale : ${formatDuration(maxMinutes)}.`
          : `${chosen ? `${ROOM_TYPE_LABELS[chosen.room_type]} · ${chosen.building} · ${chosen.capacity} places. ` : ''}Durée maximale : ${formatDuration(maxMinutes)}.`
      }
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Annuler
          </button>
          <button type="submit" className="button-primary" disabled={busy}>
            {booking
              ? busy
                ? 'Enregistrement…'
                : 'Enregistrer'
              : repeat
                ? busy
                  ? 'Vérification…'
                  : 'Vérifier les séances'
                : busy
                  ? 'Réservation…'
                  : 'Réserver'}
          </button>
        </>
      }
    >
      <div className="form-grid booking-form-grid">
        {booking && (
          <div className="field booking-room">
            <label htmlFor="booking-room">Salle</label>
            <select
              id="booking-room"
              className="select"
              value={roomId}
              onChange={(event) => {
                setRoomId(Number(event.target.value))
                setConflict(null)
              }}
              data-autofocus
            >
            
              {!rooms.some((item) => item.id === booking.room.id) && (
                <option value={booking.room.id}>
                  {booking.room.code} · {booking.room.capacity} places
                </option>
              )}
              {otherRoom && !rooms.some((item) => item.id === otherRoom.id) && (
                <option value={otherRoom.id}>
                  {otherRoom.code} · {otherRoom.capacity} places
                </option>
              )}
              {rooms.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} · {ROOM_TYPE_LABELS[item.room_type]} · {item.capacity} places
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="field">
          <label htmlFor="booking-date">Date</label>
          <input
            id="booking-date"
            className="input"
            type="date"
            value={form.date}
            onChange={(event) => update('date', event.target.value)}
            aria-invalid={!!errors.date}
            aria-describedby={errors.date ? 'booking-date-error' : undefined}
          />
          {errors.date && (
            <p id="booking-date-error" className="field-error">
              {errors.date}
            </p>
          )}
        </div>
        <div className="field">
          <label htmlFor="booking-start">Début</label>
          <select
            id="booking-start"
            className="select"
            value={form.start}
            onChange={(event) => update('start', event.target.value)}
            aria-invalid={!!errors.slot}
            aria-describedby={errors.slot ? 'booking-slot-error' : undefined}
          >
            {START_OPTIONS.map((time) => (
              <option key={time}>{time}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="booking-end">Fin</label>
          <select
            id="booking-end"
            className="select"
            value={form.end}
            onChange={(event) => update('end', event.target.value)}
            aria-invalid={!!errors.slot}
            aria-describedby={errors.slot ? 'booking-slot-error' : undefined}
          >
            {END_OPTIONS.map((time) => (
              <option key={time}>{time}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="booking-participants">Participants</label>
          <input
            id="booking-participants"
            className="input"
            type="number"
            min={1}
            max={capacity || undefined}
            inputMode="numeric"
            value={form.participants}
            onChange={(event) => update('participants', event.target.value)}
            aria-invalid={!!errors.participants}
            aria-describedby={errors.participants ? 'booking-participants-error' : undefined}
          />
          {errors.participants && (
            <p id="booking-participants-error" className="field-error">
              {errors.participants}
            </p>
          )}
        </div>
        {errors.slot && (
          <p id="booking-slot-error" className="field-error booking-slot-error">
            {errors.slot}
          </p>
        )}
        <div className="field booking-purpose">
          <label htmlFor="booking-purpose">Motif</label>
          <input
            id="booking-purpose"
            className="input"
            value={form.purpose}
            maxLength={200}
            placeholder="Révision en groupe, soutenance, réunion de club…"
            onChange={(event) => update('purpose', event.target.value)}
            aria-invalid={!!errors.purpose}
            aria-describedby={errors.purpose ? 'booking-purpose-error' : undefined}
            data-autofocus={booking ? undefined : true}
          />
          {errors.purpose && (
            <p id="booking-purpose-error" className="field-error">
              {errors.purpose}
            </p>
          )}
        </div>
        {canRepeat && (
          <div className="field booking-repeat">
            <label className="check">
              <input type="checkbox" checked={repeat} onChange={(event) => setRepeat(event.target.checked)} />
              Répéter chaque semaine
            </label>
            {repeat && (
              <>
                <label htmlFor="booking-until">Jusqu'au</label>
                <input
                  id="booking-until"
                  className="input"
                  type="date"
                  value={until}
                  min={isValidIsoDate(form.date) ? addDays(form.date, 7) : undefined}
                  max={semesterEnd ?? undefined}
                  onChange={(event) => setUntil(event.target.value)}
                  aria-invalid={!!errors.until}
                  aria-describedby={errors.until ? 'booking-until-error' : 'booking-until-hint'}
                />
                <p id="booking-until-hint" className="field-hint">
                  Même jour et mêmes heures chaque semaine
                  {semesterEnd
                    ? `, au plus tard le ${formatLongDate(semesterEnd).toLowerCase()} (fin du semestre)`
                    : ''}
                  .
                </p>
                {errors.until && (
                  <p id="booking-until-error" className="field-error">
                    {errors.until}
                  </p>
                )}
              </>
            )}
          </div>
        )}
      </div>
      {serverError && (
        <p className="notice notice-error" role="alert">
          {serverError}
        </p>
      )}
      {conflict && (
        <ConflictPanel
          conflict={conflict}
          onChooseRoom={chooseRoom}
          onChooseSlot={chooseSlot}
          onWait={conflict.occupied.some((slot) => slot.mine) ? undefined : wait}
          waiting={waiting}
          onTake={takeRoom}
          taking={busy}
        />
      )}
    </Dialog>
  )
}
