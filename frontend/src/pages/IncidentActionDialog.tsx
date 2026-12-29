

import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  closeIncidentRoom,
  commentIncident,
  INCIDENT_CATEGORY_LABELS,
  resolveIncident,
  type Incident,
} from '../api/incidents'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'

export type IncidentAction = 'comment' | 'resolve' | 'close-room'

interface Props {
  session: Session
  incident: Incident
  action: IncidentAction
  onClose: () => void
  onDone: (incident: Incident) => void
}

const MAX_COMMENT = 2000
const MAX_REASON = 200

const TEXTS: Record<
  IncidentAction,
  { title: string; description: string; label: string; placeholder: string; submit: string; busy: string; missing: string }
> = {
  comment: {
    title: "Commenter l'incident",
    description: "l'auteur du signalement voit le commentaire et en est prévenu.",
    label: 'Commentaire',
    placeholder: 'Le technicien passe jeudi matin.',
    submit: 'Commenter',
    busy: 'Envoi…',
    missing: "Écrivez votre commentaire (3 caractères au moins) : l'auteur du signalement le lira.",
  },
  resolve: {
    title: "Clôturer l'incident",
    description: "l'incident passe « Résolu » et son auteur est prévenu.",
    label: 'Commentaire de clôture',
    placeholder: 'Lampe du vidéoprojecteur remplacée.',
    submit: 'Clôturer',
    busy: 'Clôture…',
    missing: '',
  },
  'close-room': {
    title: "Mettre la salle hors service depuis l'incident",
    description:
      'elle ne peut plus être réservée. Ses réservations à venir sont annulées et leurs titulaires prévenus avec ce motif.',
    label: 'Motif',
    placeholder: 'Panne électrique',
    submit: 'Mettre hors service',
    busy: 'Enregistrement…',
    missing: 'Indiquez le motif (3 caractères au moins) : il sera donné aux titulaires des réservations.',
  },
}

export default function IncidentActionDialog({ session, incident, action, onClose, onDone }: Props) {
  const closing = action === 'close-room'
  const texts = TEXTS[action]
  const [text, setText] = useState(closing ? `Panne signalée (${INCIDENT_CATEGORY_LABELS[incident.category]})` : '')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const resolving = action === 'resolve'

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = text.trim()
    if (!resolving && value.length < 3) {
      setFieldError(texts.missing)
      return
    }
    setFieldError(null)
    setBusy(true)
    try {
      onDone(
        closing
          ? await closeIncidentRoom(session, incident.id, value)
          : resolving
            ? await resolveIncident(session, incident.id, value)
            : await commentIncident(session, incident.id, value),
      )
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
      title={`${texts.title} n°${incident.id}`}
      description={`Salle ${incident.room_code} : ${texts.description}`}
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className={closing ? 'button-danger' : 'button-primary'} disabled={busy}>
            {busy ? texts.busy : texts.submit}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="incident-action-text">
          {texts.label}
          {resolving && <span className="field-optional"> (facultatif)</span>}
        </label>
        <textarea
          id="incident-action-text"
          className="textarea"
          rows={4}
          maxLength={closing ? MAX_REASON : MAX_COMMENT}
          value={text}
          placeholder={texts.placeholder}
          onChange={(event) => setText(event.target.value)}
          aria-invalid={!!fieldError}
          aria-describedby={fieldError ? 'incident-action-error' : undefined}
          data-autofocus
        />
        {fieldError && (
          <p id="incident-action-error" className="field-error">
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
