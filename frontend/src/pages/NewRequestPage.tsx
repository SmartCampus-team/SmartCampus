// Nouvelle demande administrative (SC-34, EF-REQ-01, EF-REQ-02) : l'étudiant choisit un type et
// décrit sa demande ; son nom et son e-mail viennent de son compte. Après le dépôt, le numéro
// DA-AAAA-NNNNN attribué par l'API s'affiche (SC-35 : lien vers « Mes demandes »). Adresse : #/demandes/nouvelle
// SC-44 : jusqu'à 3 pièces justificatives, envoyées juste après le dépôt ; une pièce refusée par l'API
// est signalée avec sa raison et peut être jointe ensuite depuis le détail de la demande.

import { useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  createRequest,
  REQUEST_STATUS_LABELS,
  REQUEST_TYPE_LABELS,
  REQUEST_TYPES,
  uploadAttachment,
  type AdminRequest,
  type RequestType,
} from '../api/requests'
import type { Session } from '../auth/session'
import { AttachmentPicker } from '../components/Attachments'
import { CheckIcon, FileIcon } from '../components/icons'
import { Link } from '../router'
import { requestPath } from './RequestDetailPage'
import './NewRequestPage.css'

interface Props {
  session: Session
}

const MAX_DESCRIPTION = 2000

export default function NewRequestPage({ session }: Props) {
  const [requestType, setRequestType] = useState<RequestType>('attestation_scolarite')
  const [description, setDescription] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<AdminRequest | null>(null)
  const [files, setFiles] = useState<File[]>([]) // SC-44
  const [attached, setAttached] = useState<string[]>([])
  const [failures, setFailures] = useState<string[]>([]) // raisons données par l'API

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = description.trim()
    setError(text.length < 3 ? 'Décrivez votre demande (3 caractères au moins).' : null)
    setServerError(null)
    if (text.length < 3) return

    setBusy(true)
    let request: AdminRequest
    try {
      request = await createRequest(session, { request_type: requestType, description: text })
    } catch (err) {
      setServerError(errorMessage(err))
      setBusy(false)
      return
    }
    // La demande existe : chaque pièce part ensuite, l'une après l'autre (SC-44)
    const sent: string[] = []
    const refused: string[] = []
    for (const file of files) {
      try {
        await uploadAttachment(session, request.id, file)
        sent.push(file.name)
      } catch (err) {
        refused.push(errorMessage(err))
      }
    }
    setAttached(sent)
    setFailures(refused)
    setCreated(request)
    setBusy(false)
  }

  function startOver() {
    setCreated(null)
    setDescription('')
    setRequestType('attestation_scolarite')
    setFiles([])
    setAttached([])
    setFailures([])
  }

  if (created) {
    return (
      <>
        <header className="page-head">
          <div>
            <h1>Demande déposée</h1>
            <p>La scolarité va la prendre en charge ; son statut change à chaque étape.</p>
          </div>
        </header>
        <section className="panel request-created" role="status" aria-live="polite">
          <CheckIcon className="request-created-icon" />
          <p className="request-created-label">Numéro de votre demande</p>
          <p className="request-created-number">{created.number}</p>
          <p>
            {REQUEST_TYPE_LABELS[created.request_type]} · statut « {REQUEST_STATUS_LABELS[created.status]} ». Notez ce
            numéro : il identifie votre demande auprès de la scolarité.
          </p>
          {attached.length > 0 && (
            <p className="request-created-files">
              Pièce{attached.length > 1 ? 's' : ''} jointe{attached.length > 1 ? 's' : ''} : {attached.join(', ')}
            </p>
          )}
          {failures.length > 0 && (
            <div className="notice notice-error request-created-failures" role="alert">
              <p>Certaines pièces n'ont pas été jointes :</p>
              <ul>
                {failures.map((failure) => (
                  <li key={failure}>{failure}</li>
                ))}
              </ul>
              <p>Vous pouvez les joindre depuis le détail de la demande, tant qu'elle est en attente.</p>
            </div>
          )}
          <div className="form-actions">
            <button type="button" className="button-secondary" onClick={startOver}>
              Déposer une autre demande
            </button>
            <Link to={requestPath(created.id, '/demandes')} className="button-secondary">
              Voir la demande
            </Link>
            <Link to="/demandes" className="button-secondary">
              Voir mes demandes
            </Link>
          </div>
        </section>
      </>
    )
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Nouvelle demande</h1>
          <p>Demandez un document ou signalez un problème à la scolarité, sans vous déplacer au guichet.</p>
        </div>
      </header>

      <form className="panel request-form" onSubmit={handleSubmit} noValidate>
        <fieldset className="request-applicant">
          <legend>Demandeur</legend>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="request-name">Nom</label>
              <input id="request-name" className="input" value={session.user.full_name} readOnly />
            </div>
            <div className="field">
              <label htmlFor="request-email">E-mail</label>
              <input id="request-email" className="input" value={session.user.email} readOnly />
            </div>
          </div>
          <p className="field-hint">Repris de votre compte : ils ne se modifient pas ici.</p>
        </fieldset>

        <div className="field">
          <label htmlFor="request-type">Type de demande</label>
          <select
            id="request-type"
            className="select"
            value={requestType}
            onChange={(event) => setRequestType(event.target.value as RequestType)}
          >
            {REQUEST_TYPES.map((value) => (
              <option key={value} value={value}>
                {REQUEST_TYPE_LABELS[value]}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="request-description">Description</label>
          <textarea
            id="request-description"
            className="textarea"
            rows={6}
            maxLength={MAX_DESCRIPTION}
            value={description}
            placeholder="Précisez ce dont vous avez besoin : nombre d'exemplaires, semestre concerné, destinataire…"
            onChange={(event) => setDescription(event.target.value)}
            aria-invalid={!!error}
            aria-describedby={
              error ? 'request-description-error request-description-count' : 'request-description-count'
            }
          />
          <p id="request-description-count" className="field-hint request-count">
            {description.length} / {MAX_DESCRIPTION} caractères
          </p>
          {error && (
            <p id="request-description-error" className="field-error">
              {error}
            </p>
          )}
        </div>

        <AttachmentPicker files={files} onChange={setFiles} />

        {serverError && (
          <p className="notice notice-error" role="alert">
            {serverError}
          </p>
        )}

        <div className="form-actions">
          <button type="submit" className="button-primary" disabled={busy}>
            <FileIcon />
            {busy ? (files.length > 0 ? 'Dépôt et envoi des pièces…' : 'Dépôt…') : 'Déposer la demande'}
          </button>
        </div>
      </form>
    </>
  )
}
