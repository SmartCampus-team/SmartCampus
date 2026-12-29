import { useEffect, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { fetchRequestAgents, reassignRequest, type RequestDetail, type RequestStudent } from '../api/requests'
import type { Session } from '../auth/session'
import Dialog from '../components/Dialog'

interface Props {
  session: Session
  request: RequestDetail
  onClose: () => void
  onReassigned: (request: RequestDetail) => void
}

export default function ReassignRequestDialog({ session, request, onClose, onReassigned }: Props) {
  const [agents, setAgents] = useState<RequestStudent[] | null>(null)
  const [agentId, setAgentId] = useState('')
  const [comment, setComment] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const current = request.agent?.id

  useEffect(() => {
    fetchRequestAgents(session)
      .then((list) => setAgents(list.filter((agent) => agent.id !== current)))
      .catch((err) => setError(errorMessage(err)))
  }, [session, current])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!agentId) {
      setFieldError("Choisissez l'agent qui reprend la demande.")
      return
    }
    setFieldError(null)
    setError(null)
    setBusy(true)
    try {
      onReassigned(await reassignRequest(session, request.id, Number(agentId), comment.trim()))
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
      title={`Réassigner la demande ${request.number}`}
      description={`Agent responsable : ${request.agent?.full_name ?? 'aucun'}. Le statut ne change pas ; le changement apparaît dans l'historique, visible par l'étudiant.`}
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button type="button" className="button-secondary" onClick={onClose}>
            Fermer
          </button>
          <button type="submit" className="button-primary" disabled={busy || !agents?.length}>
            {busy ? 'Réassignation…' : 'Réassigner'}
          </button>
        </>
      }
    >
      {agents?.length === 0 && <p className="notice notice-info">Aucun autre agent de scolarité actif.</p>}
      <div className="field">
        <label htmlFor="reassign-agent">Nouvel agent responsable</label>
        <select
          id="reassign-agent"
          className="select"
          value={agentId}
          onChange={(event) => setAgentId(event.target.value)}
          aria-invalid={!!fieldError}
          aria-describedby={fieldError ? 'reassign-agent-error' : undefined}
          data-autofocus
        >
          <option value="">Choisir un agent</option>
          {(agents ?? []).map((agent) => (
            <option key={agent.id} value={agent.id}>
              {agent.full_name} ({agent.email})
            </option>
          ))}
        </select>
        {fieldError && (
          <p id="reassign-agent-error" className="field-error">
            {fieldError}
          </p>
        )}
      </div>
      <div className="field reassign-comment">
        <label htmlFor="reassign-comment">
          Commentaire<span className="field-optional"> (facultatif)</span>
        </label>
        <textarea
          id="reassign-comment"
          className="textarea"
          rows={3}
          maxLength={500}
          value={comment}
          placeholder="Dossier déjà vérifié, il reste la signature."
          onChange={(event) => setComment(event.target.value)}
        />
      </div>
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  )
}
