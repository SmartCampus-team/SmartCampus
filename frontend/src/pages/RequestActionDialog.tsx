// Fenêtre d'une action de la scolarité sur une demande (SC-40) : un commentaire pour l'étudiant,
// obligatoire quand RG-15 l'exige (refus), puis, si l'action est sans retour, une étape de confirmation
// (ENF-18). L'action est envoyée à l'API seulement après la confirmation.

import { useState, type FormEvent, type ReactNode } from 'react'
import { errorMessage } from '../api/client'
import { MAX_COMMENT, type RequestDetail } from '../api/requests'
import Dialog from '../components/Dialog'
import './RequestActionDialog.css'

export interface RequestAction {
  title: string
  description: ReactNode
  label: string // libellé du commentaire
  hint: string
  placeholder: string
  required: boolean // RG-15 : commentaire obligatoire
  requiredMessage?: string
  submitLabel: string
  busyLabel: string
  danger?: boolean // bouton rouge pour l'envoi définitif
  success: string // message affiché sur le détail une fois l'action faite
  // Étape de confirmation avant l'envoi (ENF-18) ; absente : envoi direct
  confirm?: { title: string; message: ReactNode; submitLabel: string }
  send: (comment: string) => Promise<RequestDetail>
}

interface Props {
  action: RequestAction
  onClose: () => void
  onDone: (request: RequestDetail) => void
}

export default function RequestActionDialog({ action, onClose, onDone }: Props) {
  const [comment, setComment] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function send() {
    setBusy(true)
    setError(null)
    try {
      onDone(await action.send(comment.trim()))
    } catch (err) {
      setError(errorMessage(err))
      setConfirming(false)
    } finally {
      setBusy(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (confirming) {
      send()
      return
    }
    if (action.required && !comment.trim()) {
      setFieldError(action.requiredMessage ?? 'Ce commentaire est obligatoire.')
      return
    }
    setFieldError(null)
    if (action.confirm) setConfirming(true)
    else send()
  }

  // Avec une confirmation, le premier bouton mène seulement à l'étape suivante
  const final = action.danger ? 'button-danger' : 'button-primary'

  if (confirming && action.confirm) {
    return (
      <Dialog
        open
        size="small"
        title={action.confirm.title}
        description={action.confirm.message}
        onClose={onClose}
        onSubmit={handleSubmit}
        footer={
          <>
            <button type="button" className="button-secondary" onClick={() => setConfirming(false)} disabled={busy}>
              Revenir
            </button>
            <button type="submit" className={final} disabled={busy} data-autofocus>
              {busy ? action.busyLabel : action.confirm.submitLabel}
            </button>
          </>
        }
      >
        {comment.trim() && <blockquote className="request-quote">{comment.trim()}</blockquote>}
      </Dialog>
    )
  }

  return (
    <Dialog
      open
      title={action.title}
      description={action.description}
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className={action.confirm ? 'button-primary' : final} disabled={busy}>
            {busy ? action.busyLabel : action.submitLabel}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="request-action-comment">
          {action.label}
          {!action.required && <span className="field-optional"> (facultatif)</span>}
        </label>
        <textarea
          id="request-action-comment"
          className="textarea"
          rows={5}
          maxLength={MAX_COMMENT}
          value={comment}
          placeholder={action.placeholder}
          onChange={(event) => setComment(event.target.value)}
          aria-invalid={!!fieldError}
          aria-required={action.required}
          aria-describedby={fieldError ? 'request-action-error request-action-hint' : 'request-action-hint'}
          data-autofocus
        />
        <p id="request-action-hint" className="field-hint">
          {action.hint} · {comment.length} / {MAX_COMMENT}
        </p>
        {fieldError && (
          <p id="request-action-error" className="field-error">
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
