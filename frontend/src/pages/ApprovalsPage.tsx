// Demandes à valider (SC-50, EF-BOOK-06, RG-07, RG-09) : amphithéâtres demandés par les enseignants et
// demandes d'étudiants hors quota, la plus proche d'abord. Le gestionnaire valide, ou refuse avec un
// motif. Sans décision 24 h avant le début, le CronJob refuse la demande. Adresse : #/gestion/validations

import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { approveBooking, fetchPendingBookings, rejectBooking, type PendingBooking } from '../api/bookings'
import { errorMessage } from '../api/client'
import { ROOM_TYPE_LABELS } from '../api/rooms'
import { ROLE_LABELS, type Session } from '../auth/session'
import Dialog from '../components/Dialog'
import { CalendarIcon, CheckIcon, ClockIcon, CloseIcon, InfoIcon, UsersIcon } from '../components/icons'
import { formatLongDate, shortTime } from '../dates'
import './ApprovalsPage.css'

export const APPROVALS_PATH = '/gestion/validations'

function RejectDialog({
  session,
  booking,
  onClose,
  onRejected,
}: {
  session: Session
  booking: PendingBooking
  onClose: () => void
  onRejected: (booking: PendingBooking) => void
}) {
  const [reason, setReason] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (reason.trim().length < 3) {
      setFieldError('Indiquez le motif du refus (3 caractères au moins) : le demandeur le verra.')
      return
    }
    setFieldError(null)
    setBusy(true)
    try {
      onRejected(await rejectBooking(session, booking.id, reason.trim()))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      open
      size="small"
      title={`Refuser la demande de ${booking.holder.full_name}`}
      description={`Salle ${booking.room.code}, ${formatLongDate(booking.date)}, ${shortTime(booking.start)} – ${shortTime(booking.end)}. Le créneau redevient libre.`}
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className="button-danger" disabled={busy}>
            {busy ? 'Refus…' : 'Refuser la demande'}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="reject-reason">Motif du refus</label>
        <textarea
          id="reject-reason"
          className="textarea"
          rows={3}
          maxLength={200}
          value={reason}
          placeholder="L'amphithéâtre est réservé aux examens ce jour-là."
          onChange={(event) => setReason(event.target.value)}
          aria-invalid={!!fieldError}
          aria-describedby={fieldError ? 'reject-error' : undefined}
          data-autofocus
        />
        {fieldError && (
          <p id="reject-error" className="field-error">
            {fieldError}
          </p>
        )}
      </div>
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  )
}

export default function ApprovalsPage({ session }: { session: Session }) {
  const [pending, setPending] = useState<PendingBooking[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [rejecting, setRejecting] = useState<PendingBooking | null>(null)
  const [busy, setBusy] = useState<number | null>(null)

  const load = useCallback(() => {
    return fetchPendingBookings(session)
      .then((result) => {
        setPending(result)
        setError(null)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [session])

  useEffect(() => {
    load()
  }, [load])

  async function approve(booking: PendingBooking) {
    setBusy(booking.id)
    setMessage(null)
    try {
      await approveBooking(session, booking.id)
      setMessage(
        `Demande validée : ${booking.holder.full_name}, salle ${booking.room.code}, ${formatLongDate(booking.date)}.`,
      )
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleRejected(booking: PendingBooking) {
    setRejecting(null)
    setMessage(
      `Demande refusée : ${booking.holder.full_name}, salle ${booking.room.code}. Le créneau est de nouveau libre.`,
    )
    await load()
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Demandes à valider</h1>
          <p>
            Amphithéâtres demandés par les enseignants et demandes hors quota, la plus proche d'abord. Sans décision 24
            h avant le début, la demande est refusée automatiquement.
          </p>
        </div>
      </header>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="notice notice-success" role="status">
          {message}
        </p>
      )}
      {pending === null && !error && <p className="loading">Chargement des demandes…</p>}

      {pending !== null && pending.length === 0 && (
        <div className="empty-state">
          <CheckIcon className="empty-icon" />
          <p>Aucune demande en attente : tout est décidé.</p>
        </div>
      )}

      {pending !== null && pending.length > 0 && (
        <ul className="approvals">
          {pending.map((booking) => (
            <li key={booking.id} className="panel approval">
              <div className="approval-head">
                <h2>
                  Salle {booking.room.code}
                  <span className="badge badge-info">{ROOM_TYPE_LABELS[booking.room.room_type]}</span>
                </h2>
                {booking.approval_reason && (
                  <p className="approval-reason">
                    <InfoIcon />
                    {booking.approval_reason}
                  </p>
                )}
              </div>
              <ul className="approval-meta">
                <li>
                  <CalendarIcon />
                  {formatLongDate(booking.date)}
                </li>
                <li>
                  <ClockIcon />
                  {shortTime(booking.start)} – {shortTime(booking.end)}
                </li>
                <li>
                  <UsersIcon />
                  {booking.participants} participant{booking.participants > 1 ? 's' : ''}
                </li>
              </ul>
              <p className="approval-holder">
                {booking.holder.full_name} · {ROLE_LABELS[booking.holder.role]} · {booking.holder.email}
              </p>
              <p className="approval-purpose">« {booking.purpose} »</p>
              <div className="approval-actions">
                <button
                  type="button"
                  className="button-primary"
                  onClick={() => approve(booking)}
                  disabled={busy === booking.id}
                >
                  <CheckIcon />
                  Valider
                </button>
                <button
                  type="button"
                  className="button-secondary"
                  onClick={() => {
                    setMessage(null)
                    setRejecting(booking)
                  }}
                >
                  <CloseIcon />
                  Refuser
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {rejecting && (
        <RejectDialog
          session={session}
          booking={rejecting}
          onClose={() => setRejecting(null)}
          onRejected={handleRejected}
        />
      )}
    </>
  )
}
