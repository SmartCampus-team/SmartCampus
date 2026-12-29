

import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import type { BlockingCreated } from '../api/blockings'
import { errorMessage } from '../api/client'
import {
  archiveRoom,
  fetchRooms,
  ROOM_STATUS_LABELS,
  ROOM_TYPE_LABELS,
  unarchiveRoom,
  type Room,
} from '../api/rooms'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'
import {
  ArchiveIcon,
  CalendarCheckIcon,
  CalendarIcon,
  ChartIcon,
  LockIcon,
  PencilIcon,
  PlusIcon,
  QrCodeIcon,
  SettingsIcon,
  UnarchiveIcon,
} from '../components/icons'
import { defaultSlot } from '../dates'
import { Link } from '../router'
import { ALL_BOOKINGS_PATH } from './AllBookingsPage'
import BlockingDialog, { formatMoment } from './BlockingDialog'
import { planningPath } from './RoomPlanningPage'
import RoomFormDialog from './RoomFormDialog'
import { qrCodesPath } from './RoomQrCodesPage'
import './ManageRoomsPage.css'

interface Props {
  session: Session
}

const STATUS_BADGE: Record<Room['status'], string> = {
  active: 'badge badge-success',
  hors_service: 'badge badge-warning',
  archivee: 'badge badge-neutral',
}

export default function ManageRoomsPage({ session }: Props) {
  const [rooms, setRooms] = useState<Room[] | null>(null)
  const [showArchived, setShowArchived] = useState(false)
  const [filter, setFilter] = useState('')
  const [editing, setEditing] = useState<Room | 'new' | null>(null)
  const [archiving, setArchiving] = useState<Room | null>(null)
  const [blocking, setBlocking] = useState<Room | null>(null)
  const [archiveError, setArchiveError] = useState<string | null>(null)
  const [archiveBusy, setArchiveBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  const load = useCallback(() => {
    return fetchRooms(session, { includeArchived: showArchived })
      .then((list) => {
        setRooms(list)
        setLoadError(null)
      })
      .catch((error) => setLoadError(errorMessage(error)))
  }, [session, showArchived])

  useEffect(() => {
    load()
  }, [load])


  const buildings = useMemo(
    () => Array.from(new Set((rooms ?? []).map((room) => room.building))).sort(),
    [rooms],
  )

  const visibleRooms = useMemo(() => {
    const text = filter.trim().toLowerCase()
    if (!rooms || !text) return rooms ?? []
    return rooms.filter((room) => `${room.code} ${room.building}`.toLowerCase().includes(text))
  }, [rooms, filter])

  function handleSaved(room: Room, created: boolean) {
    setEditing(null)
    setMessage(created ? `Salle ${room.code} créée.` : `Salle ${room.code} modifiée.`)
    load()
  }

  function handleBlocked(created: BlockingCreated) {
    const room = blocking?.code ?? ''
    setBlocking(null)
    const count = created.cancelled_bookings
    setMessage(
      `Salle ${room} bloquée du ${formatMoment(created.start_date, created.start_time)} au ` +
        `${formatMoment(created.end_date, created.end_time)} : ${created.reason}. ` +
        (count === 0 ? 'Aucune réservation à annuler.' : `${count} réservation${count > 1 ? 's' : ''} annulée${count > 1 ? 's' : ''}.`),
    )
  }

  async function handleArchive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!archiving) return
    setArchiveBusy(true)
    setArchiveError(null)
    try {
      if (archiving.status === 'archivee') {
        const room = await unarchiveRoom(session, archiving.id)
        setMessage(
          room.status === 'hors_service'
            ? `Salle ${room.code} désarchivée : elle reste hors service (${room.status_reason}).`
            : `Salle ${room.code} désarchivée : elle peut de nouveau être réservée.`,
        )
      } else {
        const room = await archiveRoom(session, archiving.id)
        setMessage(`Salle ${room.code} archivée.`)
      }
      setArchiving(null)
      load()
    } catch (error) {
      setArchiveError(errorMessage(error))
    } finally {
      setArchiveBusy(false)
    }
  }

  function closeArchive() {
    setArchiving(null)
    setArchiveError(null)
  }

  const restoring = archiving?.status === 'archivee'

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Gestion des salles</h1>
          <p>Créez, modifiez et archivez les salles du campus. Une salle archivée n'est jamais supprimée.</p>
        </div>
        <div className="manage-actions">
          <Link to={ALL_BOOKINGS_PATH} className="button-secondary">
            <CalendarCheckIcon />
            Salles réservées
          </Link>
          <Link to="/gestion/occupation" className="button-secondary">
            <ChartIcon />
            Occupation
          </Link>
          <Link to={qrCodesPath()} className="button-secondary">
            <QrCodeIcon />
            QR codes
          </Link>
          <Link to="/gestion/equipements" className="button-secondary">
            <SettingsIcon />
            Catalogue d'équipements
          </Link>
          <button
            type="button"
            className="button-primary"
            onClick={() => {
              setMessage(null)
              setEditing('new')
            }}
          >
            <PlusIcon />
            Nouvelle salle
          </button>
        </div>
      </header>

      {message && (
        <p className="notice notice-success manage-message" role="status">
          {message}
        </p>
      )}
      {loadError && (
        <p className="notice notice-error" role="alert">
          {loadError}
        </p>
      )}

      <div className="toolbar">
        <div className="toolbar-filters">
          <div className="field">
            <label htmlFor="manage-filter">Rechercher</label>
            <input
              id="manage-filter"
              className="input"
              type="search"
              placeholder="Code ou bâtiment"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={showArchived}
              onChange={(event) => setShowArchived(event.target.checked)}
            />
            Afficher les salles archivées
          </label>
        </div>
        {rooms && (
          <p className="toolbar-count">
            {visibleRooms.length} salle{visibleRooms.length > 1 ? 's' : ''}
          </p>
        )}
      </div>

      {rooms === null && !loadError && <p className="loading">Chargement des salles…</p>}
      {rooms !== null && visibleRooms.length === 0 && (
        <p className="empty-state">
          {rooms.length === 0 ? 'Aucune salle pour le moment : créez la première.' : 'Aucune salle ne correspond.'}
        </p>
      )}

      {visibleRooms.length > 0 && (
        <div className="table-wrap">
          <table className="data-table">
            <caption className="visually-hidden">Salles du campus</caption>
            <thead>
              <tr>
                <th scope="col">Code</th>
                <th scope="col">Type</th>
                <th scope="col">Bâtiment</th>
                <th scope="col">Capacité</th>
                <th scope="col">Équipements</th>
                <th scope="col">Statut</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {visibleRooms.map((room) => {
                const archived = room.status === 'archivee'
                return (
                  <tr key={room.id} className={archived ? 'is-muted' : undefined}>
                    <td className="cell-strong">{room.code}</td>
                    <td>{ROOM_TYPE_LABELS[room.room_type]}</td>
                    <td>{room.building}</td>
                    <td>{room.capacity}</td>
                    <td className="cell-equipment">
                      {room.equipment.length > 0 ? room.equipment.map((item) => item.label).join(', ') : '—'}
                    </td>
                    <td>
                      <span className={STATUS_BADGE[room.status]}>{ROOM_STATUS_LABELS[room.status]}</span>
                    </td>
                    <td>
                      <div className="table-actions">
                        <Link
                          to={planningPath(room.id, { back: '/gestion/salles' })}
                          className="icon-button"
                          aria-label={`Planning de la salle ${room.code}`}
                          title="Planning"
                        >
                          <CalendarIcon />
                        </Link>
                        {!archived && (
                          <Link
                            to={qrCodesPath(room.id)}
                            className="icon-button"
                            aria-label={`QR code de la salle ${room.code}`}
                            title="QR code"
                          >
                            <QrCodeIcon />
                          </Link>
                        )}
                        {archived && (
                          <button
                            type="button"
                            className="icon-button"
                            onClick={() => {
                              setMessage(null)
                              setArchiving(room)
                            }}
                            aria-label={`Désarchiver la salle ${room.code}`}
                            title="Désarchiver"
                          >
                            <UnarchiveIcon />
                          </button>
                        )}
                        {!archived && (
                          <>
                            <button
                              type="button"
                              className="icon-button"
                              onClick={() => {
                                setMessage(null)
                                setEditing(room)
                              }}
                              aria-label={`Modifier la salle ${room.code}`}
                              title="Modifier"
                            >
                              <PencilIcon />
                            </button>
                            <button
                              type="button"
                              className="icon-button"
                              onClick={() => {
                                setMessage(null)
                                setBlocking(room)
                              }}
                              aria-label={`Bloquer la salle ${room.code}`}
                              title="Bloquer sur une période"
                            >
                              <LockIcon />
                            </button>
                            <button
                              type="button"
                              className="icon-button is-danger"
                              onClick={() => {
                                setMessage(null)
                                setArchiving(room)
                              }}
                              aria-label={`Archiver la salle ${room.code}`}
                              title="Archiver"
                            >
                              <ArchiveIcon />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {editing && (
        <RoomFormDialog
          session={session}
          room={editing === 'new' ? null : editing}
          buildings={buildings}
          onClose={() => setEditing(null)}
          onSaved={handleSaved}
        />
      )}

      {blocking && (
        <BlockingDialog
          session={session}
          room={blocking}
          initialDate={defaultSlot().date}
          onClose={() => setBlocking(null)}
          onBlocked={handleBlocked}
        />
      )}

      <Dialog
        open={archiving !== null}
        size="small"
        title={`${restoring ? 'Désarchiver' : 'Archiver'} la salle ${archiving?.code ?? ''} ?`}
        description={
          restoring
            ? 'Elle revient dans la liste et dans la recherche, avec ses équipements et son historique de réservations.'
            : 'Elle disparaîtra de la liste et de la recherche. Ses réservations passées restent en base. Vous pourrez la désarchiver.'
        }
        onClose={closeArchive}
        onSubmit={handleArchive}
        footer={
          <>
            <button type="button" className="button-secondary" onClick={closeArchive}>
              Annuler
            </button>
            <button type="submit" className={restoring ? 'button-primary' : 'button-danger'} disabled={archiveBusy}>
              {restoring ? <UnarchiveIcon /> : <ArchiveIcon />}
              {restoring
                ? archiveBusy
                  ? 'Désarchivage…'
                  : 'Désarchiver'
                : archiveBusy
                  ? 'Archivage…'
                  : 'Archiver'}
            </button>
          </>
        }
      >
        {archiveError && (
          <p className="notice notice-error" role="alert">
            {archiveError}
          </p>
        )}
      </Dialog>
    </>
  )
}
