// Signaler un incident sur une salle (SC-55, EF-INCID-01) : salle, catégorie, description et photo
// facultative (JPG ou PNG, 5 Mo au plus, contrôlée par l'API comme une pièce de SC-44).
// L'incident naît « Ouvert » ; le gestionnaire des salles le voit dans sa liste.
// Adresse : #/incidents/nouveau, ou #/incidents/nouveau?salle=3 depuis la fiche d'une salle.
// SC-56 : après l'envoi, le signalement se suit dans « Mes signalements ».

import { useEffect, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  INCIDENT_CATEGORIES,
  INCIDENT_CATEGORY_HINTS,
  INCIDENT_CATEGORY_LABELS,
  INCIDENT_DESCRIPTION_MAX,
  INCIDENT_DESCRIPTION_MIN,
  INCIDENT_STATUS_LABELS,
  PHOTO_ACCEPT,
  PHOTO_RULES,
  photoProblem,
  reportIncident,
  type Incident,
  type IncidentCategory,
} from '../api/incidents'
import { fetchRooms, type Room } from '../api/rooms'
import type { Session } from '../auth/session'
import { AttachmentPicker } from '../components/Attachments'
import { AlertIcon, CheckIcon, ChevronLeftIcon } from '../components/icons'
import { Link, type Location } from '../router'
import './ReportIncidentPage.css'

export const REPORT_INCIDENT_PATH = '/incidents/nouveau'

interface Props {
  session: Session
  location: Location
}

type Errors = Partial<Record<'room' | 'description', string>>

export default function ReportIncidentPage({ session, location }: Props) {
  const fromRoom = Number(location.query.get('salle')) || null
  const [rooms, setRooms] = useState<Room[] | null>(null)
  const [roomId, setRoomId] = useState<number | null>(fromRoom)
  const [category, setCategory] = useState<IncidentCategory>('audiovisuel')
  const [description, setDescription] = useState('')
  const [photos, setPhotos] = useState<File[]>([])
  const [errors, setErrors] = useState<Errors>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<Incident | null>(null)

  useEffect(() => {
    fetchRooms(session)
      .then(setRooms)
      .catch((error) => setServerError(errorMessage(error)))
  }, [session])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = description.trim()
    const found: Errors = {}
    if (roomId === null) found.room = 'Choisissez la salle concernée.'
    if (text.length < INCIDENT_DESCRIPTION_MIN) {
      found.description = `Décrivez la panne (${INCIDENT_DESCRIPTION_MIN} caractères au moins).`
    }
    setErrors(found)
    setServerError(null)
    if (roomId === null || Object.keys(found).length > 0) return

    setBusy(true)
    try {
      setCreated(
        await reportIncident(session, { room_id: roomId, category, description: text, photo: photos[0] ?? null }),
      )
    } catch (error) {
      setServerError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  function startOver() {
    setCreated(null)
    setDescription('')
    setPhotos([])
    setCategory('audiovisuel')
  }

  const room = rooms?.find((item) => item.id === roomId)
  const back = fromRoom ? `/salles/${fromRoom}` : '/salles'

  if (created) {
    return (
      <>
        <header className="page-head">
          <div>
            <h1>Incident signalé</h1>
            <p>
              Le gestionnaire des salles le voit dans sa liste et va le prendre en charge ; suivez son statut dans « Mes
              signalements ».
            </p>
          </div>
        </header>
        <section className="panel incident-created" role="status" aria-live="polite">
          <CheckIcon className="incident-created-icon" />
          <p className="incident-created-title">
            Incident n°{created.id} · salle {created.room_code}
          </p>
          <p>
            {INCIDENT_CATEGORY_LABELS[created.category]} · statut « {INCIDENT_STATUS_LABELS[created.status]} »
            {created.has_photo ? ' · photo jointe' : ''}.
          </p>
          <div className="form-actions">
            <button type="button" className="button-secondary" onClick={startOver}>
              Signaler un autre incident
            </button>
            <Link to={`/salles/${created.room_id}`} className="button-secondary">
              Retour à la salle {created.room_code}
            </Link>
            <Link to="/incidents" className="button-primary">
              Suivre mes signalements
            </Link>
          </div>
        </section>
      </>
    )
  }

  return (
    <>
      <Link to={back} className="back-link">
        <ChevronLeftIcon />
        {fromRoom && room ? `Retour à la salle ${room.code}` : 'Retour aux salles'}
      </Link>
      <header className="page-head">
        <div>
          <h1>Signaler un incident</h1>
          <p>Une panne ou un problème dans une salle : le gestionnaire des salles le fera réparer.</p>
        </div>
      </header>

      <form className="panel incident-form" onSubmit={handleSubmit} noValidate>
        <div className="field">
          <label htmlFor="incident-room">Salle</label>
          <select
            id="incident-room"
            className="select"
            value={roomId ?? ''}
            onChange={(event) => {
              setRoomId(event.target.value ? Number(event.target.value) : null)
              if (errors.room) setErrors({ ...errors, room: undefined })
            }}
            disabled={!rooms}
            aria-invalid={!!errors.room}
            aria-describedby={errors.room ? 'incident-room-error' : undefined}
          >
            <option value="">{rooms ? 'Choisir une salle' : 'Chargement des salles…'}</option>
            {rooms?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} · {item.building}
              </option>
            ))}
          </select>
          {errors.room && (
            <p id="incident-room-error" className="field-error">
              {errors.room}
            </p>
          )}
        </div>

        <div className="field">
          <label htmlFor="incident-category">Catégorie</label>
          <select
            id="incident-category"
            className="select"
            value={category}
            onChange={(event) => setCategory(event.target.value as IncidentCategory)}
          >
            {INCIDENT_CATEGORIES.map((value) => (
              <option key={value} value={value}>
                {INCIDENT_CATEGORY_LABELS[value]} ({INCIDENT_CATEGORY_HINTS[value]})
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="incident-description">Description</label>
          <textarea
            id="incident-description"
            className="textarea"
            rows={5}
            maxLength={INCIDENT_DESCRIPTION_MAX}
            value={description}
            placeholder="Ce qui ne fonctionne pas, depuis quand, où dans la salle…"
            onChange={(event) => {
              setDescription(event.target.value)
              if (errors.description) setErrors({ ...errors, description: undefined })
            }}
            aria-invalid={!!errors.description}
            aria-describedby={
              errors.description
                ? 'incident-description-error incident-description-count'
                : 'incident-description-count'
            }
          />
          <p id="incident-description-count" className="field-hint incident-count">
            {description.length} / {INCIDENT_DESCRIPTION_MAX} caractères
          </p>
          {errors.description && (
            <p id="incident-description-error" className="field-error">
              {errors.description}
            </p>
          )}
        </div>

        <AttachmentPicker
          files={photos}
          onChange={setPhotos}
          max={1}
          label="Photo"
          accept={PHOTO_ACCEPT}
          check={photoProblem}
          rules={PHOTO_RULES}
        />

        {serverError && (
          <p className="notice notice-error" role="alert">
            {serverError}
          </p>
        )}

        <div className="form-actions">
          <Link to={back} className="button-secondary">
            Annuler
          </Link>
          <button type="submit" className="button-primary" disabled={busy}>
            <AlertIcon />
            {busy ? 'Envoi…' : "Signaler l'incident"}
          </button>
        </div>
      </form>
    </>
  )
}
