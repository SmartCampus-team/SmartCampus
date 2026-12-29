import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import type { PlanningEntry } from '../api/planning'
import type { Room } from '../api/rooms'
import { joinWaitlist } from '../api/waitlist'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'
import { formatLongDate, shortTime } from '../dates'

interface Props {
  session: Session
  room: Room
  entry: PlanningEntry
  onClose: () => void
  onJoined: (message: string) => void
}

export default function JoinWaitlistDialog({ session, room, entry, onClose, onJoined }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const slot = `${formatLongDate(entry.day)}, ${shortTime(entry.start)} – ${shortTime(entry.end)}`

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await joinWaitlist(session, { room_id: room.id, date: entry.day, start: entry.start, end: entry.end })
      onJoined(`Vous êtes en liste d'attente : salle ${room.code}, ${slot}. Vous serez prévenu si le créneau se libère.`)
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
      title="S'inscrire en liste d'attente ?"
      description={`Salle ${room.code}, ${slot}. Si le créneau se libère, tous les inscrits sont prévenus : le premier qui réserve l'obtient.`}
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className="button-primary" disabled={busy} data-autofocus>
            {busy ? 'Inscription…' : "M'inscrire"}
          </button>
        </>
      }
    >
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  )
}
