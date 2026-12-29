import type { BookingConflict, BookingRoom, OccupiedSlot } from '../api/bookings'
import { BellIcon } from '../components/icons'
import { shortTime } from '../dates'

interface Props {
  conflict: BookingConflict
  onChooseRoom: (room: BookingRoom) => void
  onChooseSlot: (date: string, start: string, end: string) => void
  onWait?: () => void
  onTake: () => void
  taking: boolean
  waiting: 'idle' | 'busy' | 'done'
}

function Occupation({ slot }: { slot: OccupiedSlot }) {
  const hours = `${shortTime(slot.start)} – ${shortTime(slot.end)}`
  if (slot.kind === 'blocage') {
    return (
      <li>
        <strong>{hours}</strong> : salle bloquée ({slot.reason})
      </li>
    )
  }
  const pending = slot.status === 'en_attente' ? ', en attente de validation' : ''
  if (slot.mine) {
    return (
      <li>
        <strong>{hours}</strong> : votre propre réservation{pending}
      </li>
    )
  }
  return (
    <li>
      <strong>{hours}</strong> : réservée{slot.can_take && ' par un étudiant'}
      {slot.holder && (
        <>
          {' '}
          par {slot.holder.full_name} (<a href={`mailto:${slot.holder.email}`}>{slot.holder.email}</a>)
        </>
      )}
      {pending}
    </li>
  )
}

export default function ConflictPanel({ conflict, onChooseRoom, onChooseSlot, onWait, waiting, onTake, taking }: Props) {
  const canTake = conflict.occupied.length > 0 && conflict.occupied.every((slot) => slot.can_take)
  return (
    <section className="conflict" aria-label="Résoudre le conflit">
      <div>
        <h3>Déjà occupée sur ce créneau</h3>
        <ul>
          {conflict.occupied.map((slot) => (
            <Occupation key={`${slot.kind}-${slot.date}-${slot.start}`} slot={slot} />
          ))}
        </ul>
      </div>
      {canTake && (
        <div>
          <h3>Vous êtes prioritaire</h3>
          <p>
            Si vous prenez la salle, la réservation de l'étudiant est annulée. Il est prévenu et reçoit la liste des
            autres salles libres.
          </p>
          <div className="conflict-choices conflict-take">
            <button type="button" className="button-primary" onClick={onTake} disabled={taking}>
              {taking ? 'Réservation…' : 'Prendre la salle'}
            </button>
          </div>
        </div>
      )}
      <div>
        <h3>Autres salles libres au même horaire</h3>
        {conflict.rooms.length === 0 ? (
          <p>Aucune salle assez grande n'est libre à cet horaire.</p>
        ) : (
          <div className="conflict-choices">
            {conflict.rooms.map((room) => (
              <button key={room.id} type="button" className="button-secondary" onClick={() => onChooseRoom(room)}>
                {room.code} · {room.capacity} places
              </button>
            ))}
          </div>
        )}
      </div>
      <div>
        <h3>Autres créneaux dans la même salle</h3>
        {conflict.slots.length === 0 ? (
          <p>Aucun autre créneau de cette durée ce jour-là.</p>
        ) : (
          <div className="conflict-choices">
            {conflict.slots.map((slot) => (
              <button
                key={slot.start}
                type="button"
                className="button-secondary"
                onClick={() => onChooseSlot(slot.date, slot.start, slot.end)}
              >
                {shortTime(slot.start)} – {shortTime(slot.end)}
              </button>
            ))}
          </div>
        )}
      </div>
      {onWait && conflict.occupied.some((slot) => slot.kind === 'reservation') && (
        <div>
          <h3>Vous tenez à ce créneau ?</h3>
          {waiting === 'done' ? (
            <p role="status">
              Vous êtes en liste d'attente : vous serez prévenu si le créneau se libère. Votre inscription est dans «
              Mes réservations ».
            </p>
          ) : (
            <button type="button" className="button-secondary" onClick={onWait} disabled={waiting === 'busy'}>
              <BellIcon />
              {waiting === 'busy' ? 'Inscription…' : "S'inscrire en liste d'attente"}
            </button>
          )}
        </div>
      )}
    </section>
  )
}
