// Mettre une salle hors service ou la remettre en service (SC-53, EF-ROOM-07, RG-10).
// Hors service : motif obligatoire ; la salle sort de la recherche et ses réservations non terminées
// passent « Annulée ». Remise en service : confirmation ; les réservations annulées ne reviennent pas.

import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { setBackInService, setOutOfService, type Room } from '../api/rooms'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'

interface Props {
  session: Session
  room: Room
  onClose: () => void
  onDone: (message: string) => void
}

const MIN_REASON = 3
const MAX_REASON = 200

export default function RoomServiceDialog({ session, room, onClose, onDone }: Props) {
  const out = room.status === 'active'
  const [reason, setReason] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (out && reason.trim().length < MIN_REASON) {
      setFieldError('Indiquez le motif (3 caractères au moins) : il sera donné aux titulaires des réservations.')
      return
    }
    setFieldError(null)
    setBusy(true)
    setError(null)
    try {
      if (out) {
        const result = await setOutOfService(session, room.id, reason.trim())
        const count = result.cancelled_bookings
        onDone(
          `Salle ${room.code} hors service : ${result.room.status_reason}. ` +
            (count === 0
              ? 'Aucune réservation à annuler.'
              : `${count} réservation${count > 1 ? 's' : ''} annulée${count > 1 ? 's' : ''}.`),
        )
      } else {
        await setBackInService(session, room.id)
        onDone(`Salle ${room.code} remise en service : elle peut de nouveau être réservée.`)
      }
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
      title={out ? `Mettre la salle ${room.code} hors service` : `Remettre la salle ${room.code} en service ?`}
      description={
        out
          ? 'La salle sort de la recherche et ne peut plus être réservée. Ses réservations à venir passent « Annulée » avec ce motif.'
          : 'Elle redevient réservable. Les réservations annulées par la mise hors service ne sont pas restaurées.'
      }
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className={out ? 'button-danger' : 'button-primary'} disabled={busy}>
            {busy ? 'Enregistrement…' : out ? 'Mettre hors service' : 'Remettre en service'}
          </button>
        </>
      }
    >
      {out && (
        <div className="field">
          <label htmlFor="room-service-reason">Motif</label>
          <textarea
            id="room-service-reason"
            className="textarea"
            rows={3}
            maxLength={MAX_REASON}
            value={reason}
            placeholder="Panne du vidéoprojecteur"
            onChange={(event) => setReason(event.target.value)}
            aria-invalid={!!fieldError}
            aria-describedby={fieldError ? 'room-service-error' : undefined}
            data-autofocus
          />
          {fieldError && (
            <p id="room-service-error" className="field-error">
              {fieldError}
            </p>
          )}
        </div>
      )}
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  )
}
