

import { useEffect, useState } from 'react'
import { ApiError, errorMessage } from '../api/client'
import {
  acceptRequest,
  ATTACHMENT_MAX_COUNT,
  askForInfo,
  fetchRequest,
  formatDateTime,
  REQUEST_TYPE_LABELS,
  refuseRequest,
  takeRequest,
  uploadAttachment,
  type RequestDetail,
} from '../api/requests'
import type { Session } from '../auth/session'
import { AttachmentList, AttachmentPicker } from '../components/Attachments'
import RequestStatusBadge from '../components/RequestStatusBadge'
import RequestTimeline from '../components/RequestTimeline'
import { CheckIcon, ChevronLeftIcon, CloseIcon, InfoIcon, UsersIcon } from '../components/icons'
import { Link, withQuery } from '../router'
import CloseRequestDialog from './CloseRequestDialog'
import CompleteRequestForm from './CompleteRequestForm'
import ReassignRequestDialog from './ReassignRequestDialog'
import RequestActionDialog, { type RequestAction } from './RequestActionDialog'
import StatusPage from './StatusPage'
import './RequestDetailPage.css'

interface Props {
  session: Session
  requestId: number
  back: string | null
}


export function requestPath(id: number, back?: string): string {
  return withQuery(`/demandes/${id}`, { retour: back })
}


function Answer({ request }: { request: RequestDetail }) {
  const asked =
    request.status === 'infos_demandees'
      ? request.history.find((line) => line.to_status === 'infos_demandees' && line.from_status !== line.to_status)
      : undefined
  if (asked) {
    return (
      <>
        <p className="request-decision is-info">
          <InfoIcon />
          <span>
            <strong>Informations complémentaires demandées</strong> le {formatDateTime(asked.created_at)} par{' '}
            {asked.author.full_name}
          </span>
        </p>
        <h3 className="request-subtitle">Ce qui manque</h3>
        <p className="request-response">{asked.comment}</p>
      </>
    )
  }
  if (!request.decided_at) return <p className="request-empty">La scolarité n'a pas encore répondu.</p>
  const refused = request.status === 'refusee' 
  return (
    <>
      <p className={refused ? 'request-decision is-refused' : 'request-decision is-accepted'}>
        {refused ? <CloseIcon /> : <CheckIcon />}
        <span>
          <strong>{refused ? 'Demande refusée' : 'Demande acceptée'}</strong> le {formatDateTime(request.decided_at)}
          {request.decided_by && ` par ${request.decided_by.full_name}`}
        </span>
      </p>
      {request.response && (
        <>
          <h3 className="request-subtitle">{refused ? 'Motif du refus' : 'Message de la scolarité'}</h3>
          <p className="request-response">{request.response}</p>
        </>
      )}
    </>
  )
}

export default function RequestDetailPage({ session, requestId, back }: Props) {
  const [request, setRequest] = useState<RequestDetail | null>(null)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const isRegistrar = session.user.role === 'scolarite'

  const [message, setMessage] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState<RequestAction | null>(null)

  const [files, setFiles] = useState<File[]>([])
  const [fileMessage, setFileMessage] = useState<string | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [completed, setCompleted] = useState(false) 
  const [closing, setClosing] = useState(false)
  const [reassigning, setReassigning] = useState(false)


  async function act(action: () => Promise<RequestDetail>, success: string) {
    setBusy(true)
    setMessage(null)
    setActionError(null)
    try {
      setRequest(await action())
      setMessage(success)
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }


  async function handleAttach(chosen: File[]) {
    setFiles(chosen)
    if (!request || chosen.length === 0) return
    setFileMessage(null)
    setFileError(null)
    setBusy(true)
    let sent = 0
    try {
      for (const file of chosen) {
        setRequest(await uploadAttachment(session, request.id, file))
        sent += 1
      }
    } catch (err) {
      setFileError(errorMessage(err))
    } finally {
      if (sent > 0) setFileMessage(sent > 1 ? `${sent} pièces jointes.` : 'Pièce jointe.')
      setFiles([])
      setBusy(false)
    }
  }

  function openDialog(action: RequestAction) {
    setMessage(null)
    setActionError(null)
    setDialog(action)
  }

  function handleDone(updated: RequestDetail) {
    setRequest(updated)
    setMessage(dialog?.success ?? null)
    setDialog(null)
  }

  /** Acceptation (SC-40) : message facultatif pour l'étudiant. */
  function acceptAction(id: number): RequestAction {
    return {
      title: 'Accepter la demande',
      description: 'La demande passera « Acceptée ». Vous la clôturerez une fois le document remis.',
      label: "Message pour l'étudiant",
      hint: "L'étudiant le verra sur sa demande",
      placeholder: 'Votre attestation est prête : retirez-la au guichet de la scolarité.',
      required: false,
      submitLabel: 'Accepter la demande',
      busyLabel: 'Acceptation…',
      success: "Demande acceptée : l'étudiant voit la décision sur sa demande.",
      send: (comment) => acceptRequest(session, id, comment),
    }
  }


  function refuseAction(id: number, number: string): RequestAction {
    return {
      title: 'Refuser la demande',
      description: "Le motif est obligatoire : l'étudiant le verra sur sa demande.",
      label: 'Motif du refus',
      hint: "Visible par l'étudiant",
      placeholder: "Le stage doit d'abord être validé par le responsable de filière.",
      required: true,
      requiredMessage: "Indiquez le motif du refus : l'étudiant le verra sur sa demande.",
      submitLabel: 'Continuer',
      busyLabel: 'Refus…',
      danger: true,
      confirm: {
        title: 'Confirmer le refus ?',
        message: `La demande ${number} passera « Refusée », un statut final : elle ne pourra plus être traitée. Motif envoyé à l'étudiant :`,
        submitLabel: 'Refuser la demande',
      },
      success: "Demande refusée : l'étudiant voit le motif sur sa demande.",
      send: (comment) => refuseRequest(session, id, comment),
    }
  }


  function askInfoAction(id: number): RequestAction {
    return {
      title: 'Demander des compléments',
      description: "La demande passera « Informations complémentaires demandées » jusqu'à la réponse de l'étudiant.",
      label: 'Informations ou pièce attendues',
      hint: "Visible par l'étudiant",
      placeholder: "Ajoutez une copie de votre carte d'étudiant.",
      required: true,
      requiredMessage: "Précisez les informations ou la pièce attendues : l'étudiant verra ce commentaire.",
      submitLabel: 'Envoyer la demande de compléments',
      busyLabel: 'Envoi…',
      success: "Compléments demandés : l'étudiant voit votre commentaire sur sa demande.",
      send: (comment) => askForInfo(session, id, comment),
    }
  }

  useEffect(() => {
    let active = true
    fetchRequest(session, requestId)
      .then((result) => {
        if (!active) return
        setRequest(result)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        if (err instanceof ApiError && err.status === 404) setNotFound(true)
        else setError(errorMessage(err))
      })
    return () => {
      active = false
    }
  }, [session, requestId])

  if (notFound) {
    return <StatusPage title="Demande introuvable" message="Cette demande n'existe pas ou ne vous appartient pas." />
  }

  const home = isRegistrar ? '/scolarite/demandes' : '/demandes'
  const backTo = back && back.startsWith(home) ? back : home

  return (
    <>
      <Link to={backTo} className="back-link">
        <ChevronLeftIcon />
        {isRegistrar ? 'Retour aux demandes' : 'Retour à mes demandes'}
      </Link>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {request === null && !error && <p className="loading">Chargement de la demande…</p>}

      {request && (
        <>
          <header className="page-head request-head">
            <div>
              <h1>
                Demande <span>{request.number}</span>
              </h1>
              <p>{REQUEST_TYPE_LABELS[request.request_type]}</p>
            </div>
            <RequestStatusBadge status={request.status} />
          </header>

          <div className="request-detail">
            <div className="request-column">
              <section className="panel request-main" aria-labelledby="request-info-title">
                <h2 id="request-info-title" className="panel-title">
                  Demande
                </h2>
                <dl className="request-facts">
                  <div>
                    <dt>Type</dt>
                    <dd>{REQUEST_TYPE_LABELS[request.request_type]}</dd>
                  </div>
                  <div>
                    <dt>Déposée le</dt>
                    <dd>{formatDateTime(request.created_at)}</dd>
                  </div>
                  <div>
                    <dt>Dernière mise à jour</dt>
                    <dd>{formatDateTime(request.updated_at)}</dd>
                  </div>
                  {request.agent && (
                    <div>
                      <dt>Agent responsable</dt>
                      <dd>{request.agent.full_name}</dd>
                    </div>
                  )}
                  {isRegistrar && (
                    <div>
                      <dt>Étudiant</dt>
                      <dd>
                        {request.student.full_name} ·{' '}
                        <a href={`mailto:${request.student.email}`}>{request.student.email}</a>
                      </dd>
                    </div>
                  )}
                </dl>
                <h3 className="request-subtitle">Description</h3>
                <p className="request-description">{request.description}</p>
              </section>

              <section className="panel" aria-labelledby="request-history-title">
                <h2 id="request-history-title" className="panel-title">
                  Historique
                </h2>
                <RequestTimeline history={request.history} />
              </section>
            </div>

            <div className="request-side">
              {isRegistrar && (
                <section className="panel request-actions" aria-labelledby="request-actions-title">
                  <h2 id="request-actions-title" className="panel-title">
                    Traitement
                  </h2>
                  {message && (
                    <p className="notice notice-success" role="status">
                      {message}
                    </p>
                  )}
                  {actionError && (
                    <p className="notice notice-error" role="alert">
                      {actionError}
                    </p>
                  )}
                  {request.status === 'en_attente' && (
                    <button
                      type="button"
                      className="button-primary"
                      disabled={busy}
                      onClick={() =>
                        act(
                          () => takeRequest(session, request.id),
                          "Demande prise en charge : vous en êtes l'agent responsable.",
                        )
                      }
                    >
                      <CheckIcon />
                      Prendre en charge
                    </button>
                  )}
                  {request.status === 'en_cours' && (
                    <div className="request-actions-buttons">
                      <button
                        type="button"
                        className="button-primary"
                        onClick={() => openDialog(acceptAction(request.id))}
                      >
                        <CheckIcon />
                        Accepter
                      </button>
                      <button
                        type="button"
                        className="button-secondary"
                        onClick={() => openDialog(refuseAction(request.id, request.number))}
                      >
                        <CloseIcon />
                        Refuser
                      </button>
                      <button
                        type="button"
                        className="button-secondary"
                        onClick={() => openDialog(askInfoAction(request.id))}
                      >
                        <InfoIcon />
                        Demander des compléments
                      </button>
                    </div>
                  )}
                  {request.status === 'acceptee' && (
                    <>
                      <p className="request-hint">Une fois le document remis à l'étudiant, clôturez la demande.</p>
                      <button
                        type="button"
                        className="button-primary"
                        onClick={() => {
                          setMessage(null)
                          setActionError(null)
                          setClosing(true)
                        }}
                      >
                        <CheckIcon />
                        Marquer comme terminée
                      </button>
                    </>
                  )}
                  {['en_cours', 'infos_demandees', 'acceptee'].includes(request.status) && (
                    <button
                      type="button"
                      className="button-secondary request-reassign"
                      onClick={() => {
                        setMessage(null)
                        setActionError(null)
                        setReassigning(true)
                      }}
                    >
                      <UsersIcon />
                      Réassigner à un autre agent
                    </button>
                  )}
                  {['infos_demandees', 'refusee', 'terminee'].includes(request.status) && (
                    <p className="request-empty">
                      {request.status === 'infos_demandees'
                        ? "En attente des compléments de l'étudiant."
                        : 'Aucune action : statut final.'}
                    </p>
                  )}
                </section>
              )}

              <section className="panel" aria-labelledby="request-answer-title">
                <h2 id="request-answer-title" className="panel-title">
                  Réponse de la scolarité
                </h2>
                <Answer request={request} />
                {completed && (
                  <p className="notice notice-success request-files-notice" role="status">
                    Compléments envoyés : votre demande reprend son traitement.
                  </p>
                )}
                {!isRegistrar && request.status === 'infos_demandees' && (
                  <CompleteRequestForm
                    session={session}
                    request={request}
                    remaining={ATTACHMENT_MAX_COUNT - request.attachments.length}
                    onCompleted={(updated) => {
                      setRequest(updated)
                      setCompleted(true)
                    }}
                  />
                )}
              </section>

              <section className="panel" aria-labelledby="request-files-title">
                <h2 id="request-files-title" className="panel-title">
                  Pièces jointes
                </h2>
                <AttachmentList session={session} requestId={request.id} attachments={request.attachments} />
                {fileMessage && (
                  <p className="notice notice-success request-files-notice" role="status">
                    {fileMessage}
                  </p>
                )}
                {fileError && (
                  <p className="notice notice-error request-files-notice" role="alert">
                    {fileError}
                  </p>
                )}
                {!isRegistrar &&
                  ['en_attente', 'en_cours'].includes(request.status) &&
                  request.attachments.length < ATTACHMENT_MAX_COUNT &&
                  !busy && (
                    <AttachmentPicker
                      files={files}
                      onChange={handleAttach}
                      max={ATTACHMENT_MAX_COUNT - request.attachments.length}
                      label="Ajouter une pièce"
                      optional={false}
                    />
                  )}
              </section>
            </div>
          </div>
        </>
      )}

      {dialog && <RequestActionDialog action={dialog} onClose={() => setDialog(null)} onDone={handleDone} />}
      {reassigning && request && (
        <ReassignRequestDialog
          session={session}
          request={request}
          onClose={() => setReassigning(false)}
          onReassigned={(updated) => {
            setRequest(updated)
            setReassigning(false)
            setMessage(`Demande réassignée à ${updated.agent?.full_name} : le statut ne change pas.`)
          }}
        />
      )}
      {closing && request && (
        <CloseRequestDialog
          session={session}
          request={request}
          onClose={() => setClosing(false)}
          onClosed={(updated) => {
            setRequest(updated)
            setClosing(false)
            setMessage('Demande terminée : le suivi est à jour.')
          }}
        />
      )}
    </>
  )
}
