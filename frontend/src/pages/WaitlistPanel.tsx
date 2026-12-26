import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { fetchMyWaitlist, leaveWaitlist, type WaitlistEntry } from '../api/waitlist'
import type { Session } from '../auth/session'
import { formatLongDate, shortTime } from '../dates'
import { Link } from '../router'
import { planningPath } from './RoomPlanningPage'
import './WaitlistPanel.css'

export default function WaitlistPanel({ session }: { session: Session }) {
  const [entries, setEntries] = useState<WaitlistEntry[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<number | null>(null)

  const load = useCallback(
    () =>
      fetchMyWaitlist(session)
        .then((list) => {
          setEntries(list)
          setError(null)
        })
        .catch((err) => setError(errorMessage(err))),
    [session],
  )

  useEffect(() => {
    load()
  }, [load])

  async function leave(entry: WaitlistEntry) {
    setBusy(entry.id)
    try {
      await leaveWaitlist(session, entry.id)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  if (entries.length === 0 && !error) return null

  return (
    <section className="panel waitlist" aria-labelledby="waitlist-title">
      <h2 id="waitlist-title" className="panel-title">
        Liste d'attente
      </h2>
      <p className="waitlist-note">
        Vous êtes prévenu si le créneau se libère. L'inscription n'est pas une réservation : le premier qui réserve
        l'obtient.
      </p>
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      <ul>
        {entries.map((entry) => (
          <li key={entry.id}>
            <span>
              <Link to={planningPath(entry.room.id, { date: entry.date, back: '/reservations' })}>
                Salle {entry.room.code}
              </Link>{' '}
              · {formatLongDate(entry.date)}, {shortTime(entry.start)} – {shortTime(entry.end)}
              {entry.notified_at && <span className="badge badge-info waitlist-freed">Créneau libéré, prévenu</span>}
            </span>
            <button
              type="button"
              className="button-secondary"
              onClick={() => leave(entry)}
              disabled={busy === entry.id}
              aria-label={`Quitter la liste d'attente de la salle ${entry.room.code}, ${formatLongDate(entry.date)}`}
            >
              Me retirer
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
