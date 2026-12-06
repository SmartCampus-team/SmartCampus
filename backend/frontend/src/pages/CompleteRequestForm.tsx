// Compléter sa demande (SC-42, EF-REQ-06, RG-16) : quand la scolarité demande des compléments, l'étudiant
// répond par un message, une pièce ou les deux ; la demande repasse « En cours de traitement ».
// Le formulaire n'apparaît que dans ce statut (l'API refuse les autres).

import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { completeRequest, type RequestDetail } from '../api/requests'
import type { Session } from '../auth/session'
import { AttachmentPicker } from '../components/Attachments'
import { CheckIcon } from '../components/icons'

interface Props {
  session: Session
  request: RequestDetail
  remaining: number // pièces encore possibles sur la demande (3 au plus)
  onCompleted: (request: RequestDetail) => void
}

const MAX_MESSAGE = 2000

export default function CompleteRequestForm({ session, request, remaining, onCompleted }: Props) {
  const [message, setMessage] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!message.trim() && files.length === 0) {
      setError('Ajoutez un message ou une pièce pour compléter votre demande.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      onCompleted(await completeRequest(session, request.id, message.trim(), files[0] ?? null))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="complete-form" onSubmit={handleSubmit} noValidate aria-labelledby="complete-title">
      <h3 id="complete-title" className="request-subtitle">
        Compléter ma demande
      </h3>
      <div className="field">
        <label htmlFor="complete-message">
          Message <span className="field-optional">(facultatif si vous joignez une pièce)</span>
        </label>
        <textarea
          id="complete-message"
          className="textarea"
          rows={4}
          maxLength={MAX_MESSAGE}
          value={message}
          placeholder="Voici la pièce demandée…"
          onChange={(event) => setMessage(event.target.value)}
          aria-invalid={!!error}
          aria-describedby={error ? 'complete-error' : undefined}
        />
      </div>
      {remaining > 0 && <AttachmentPicker files={files} onChange={setFiles} max={1} label="Pièce" optional={false} />}
      {error && (
        <p id="complete-error" className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="button-primary" disabled={busy}>
        <CheckIcon />
        {busy ? 'Envoi…' : 'Compléter'}
      </button>
    </form>
  )
}
