// Commenter ou clôturer un incident (SC-57, EF-INCID-03) : le commentaire est visible par l'auteur du
// signalement ; à la clôture, un dernier commentaire facultatif dit ce qui a été réparé.

import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { commentIncident, resolveIncident, type Incident } from '../api/incidents'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'

export type IncidentAction = 'comment' | 'resolve'

interface Props {
  session: Session
  incident: Incident
  action: IncidentAction
  onClose: () => void
  onDone: (incident: Incident) => void
}

const MAX_COMMENT = 2000

export default function IncidentActionDialog({ session, incident, action, onClose, onDone }: Props) {
  const [text, setText] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const resolving = action === 'resolve'

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = text.trim()
    if (!resolving && value.length < 3) {
      setFieldError("Écrivez votre commentaire (3 caractères au moins) : l'auteur du signalement le lira.")
      return
    }
    setFieldError(null)
    setBusy(true)
    try {
      onDone(
        resolving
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
      title={resolving ? `Clôturer l'incident n°${incident.id}` : `Commenter l'incident n°${incident.id}`}
      description={
        resolving
          ? `Salle ${incident.room_code} : l'incident passe « Résolu » et son auteur est prévenu.`
          : `Salle ${incident.room_code} : l'auteur du signalement voit le commentaire et en est prévenu.`
      }
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className="button-primary" disabled={busy}>
            {resolving ? (busy ? 'Clôture…' : 'Clôturer') : busy ? 'Envoi…' : 'Commenter'}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="incident-action-text">
          {resolving ? 'Commentaire de clôture' : 'Commentaire'}
          {resolving && <span className="field-optional"> (facultatif)</span>}
        </label>
        <textarea
          id="incident-action-text"
          className="textarea"
          rows={4}
          maxLength={MAX_COMMENT}
          value={text}
          placeholder={resolving ? 'Lampe du vidéoprojecteur remplacée.' : 'Le technicien passe jeudi matin.'}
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
