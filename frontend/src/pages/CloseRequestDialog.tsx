// Confirmation avant de clôturer une demande acceptée (SC-43, EF-REQ-12, ENF-18) : « Terminée » est un
// statut final, la demande ne pourra plus changer.

import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { closeRequest, type RequestDetail } from '../api/requests'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'

interface Props {
  session: Session
  request: RequestDetail
  onClose: () => void
  onClosed: (request: RequestDetail) => void
}

export default function CloseRequestDialog({ session, request, onClose, onClosed }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onClosed(await closeRequest(session, request.id))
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
      title="Clôturer la demande ?"
      description={
        <>
          Confirmez que le document a été remis à {request.student.full_name}. La demande {request.number} passera «
          Terminée », un statut final : elle ne pourra plus changer.
        </>
      }
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Pas encore
          </button>
          <button type="submit" className="button-primary" disabled={busy} data-autofocus>
            {busy ? 'Clôture…' : 'Marquer comme terminée'}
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
