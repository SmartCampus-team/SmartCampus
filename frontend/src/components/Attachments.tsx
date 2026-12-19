// Pièces justificatives d'une demande (SC-44, EF-REQ-03, RG-16, ENF-17) : la liste, téléchargée par l'API
// (jamais par une adresse publique), et le choix des fichiers avant l'envoi.
// SC-55 : le même choix sert à la photo d'un incident (formats, contrôle et règle passés en options).

import { useId, useState, type ChangeEvent } from 'react'
import { errorMessage } from '../api/client'
import {
  ATTACHMENT_ACCEPT,
  ATTACHMENT_MAX_COUNT,
  attachmentProblem,
  downloadAttachment,
  formatDate,
  formatSize,
  type Attachment,
} from '../api/requests'
import type { Session } from '../auth/session'
import { CloseIcon, FileIcon, PlusIcon } from './icons'
import './Attachments.css'

const TYPE_LABELS: Record<string, string> = { 'application/pdf': 'PDF', 'image/jpeg': 'JPG', 'image/png': 'PNG' }

export const ATTACHMENT_RULES = 'PDF, JPG ou PNG · 5 Mo au plus · 3 pièces au plus par demande'

interface ListProps {
  session: Session
  requestId: number
  attachments: Attachment[]
}

/** Les pièces de la demande ; un clic télécharge le fichier par l'API, avec le jeton de la session. */
export function AttachmentList({ session, requestId, attachments }: ListProps) {
  const [error, setError] = useState<string | null>(null)

  async function handleDownload(attachment: Attachment) {
    setError(null)
    try {
      await downloadAttachment(session, requestId, attachment)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  if (attachments.length === 0) return <p className="request-empty">Aucune pièce jointe.</p>
  return (
    <>
      <ul className="attachments">
        {attachments.map((attachment) => (
          <li key={attachment.id} className="attachment">
            <FileIcon className="attachment-icon" />
            <div className="attachment-body">
              <button type="button" className="link-button attachment-name" onClick={() => handleDownload(attachment)}>
                {attachment.filename}
              </button>
              <span className="attachment-meta">
                {TYPE_LABELS[attachment.content_type] ?? attachment.content_type} · {formatSize(attachment.size)} ·
                ajoutée le {formatDate(attachment.created_at)} par {attachment.uploaded_by.full_name}
              </span>
            </div>
          </li>
        ))}
      </ul>
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
    </>
  )
}

interface PickerProps {
  files: File[]
  onChange: (files: File[]) => void
  max?: number // pièces encore possibles sur la demande
  label?: string
  optional?: boolean // affiche « (facultatif) » après le libellé
  accept?: string // formats proposés par le sélecteur de fichiers
  check?: (file: File) => string | null // raison du refus avant l'envoi
  rules?: string // règle affichée sous le bouton
}

/** Choix des pièces avant l'envoi : chaque fichier refusé est écarté avec sa raison (RG-16). */
export function AttachmentPicker({
  files,
  onChange,
  max = ATTACHMENT_MAX_COUNT,
  label = 'Pièces justificatives',
  optional = true,
  accept = ATTACHMENT_ACCEPT,
  check = attachmentProblem,
  rules = ATTACHMENT_RULES,
}: PickerProps) {
  const id = useId()
  const [problems, setProblems] = useState<string[]>([])

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const chosen = Array.from(event.target.files ?? [])
    event.target.value = '' // pour pouvoir choisir de nouveau le même fichier
    const next = [...files]
    const refused: string[] = []
    for (const file of chosen) {
      const problem = check(file)
      if (problem) refused.push(problem)
      else if (next.length >= max) refused.push(`« ${file.name} » : ${max} pièce${max > 1 ? 's' : ''} au plus.`)
      else next.push(file)
    }
    setProblems(refused)
    onChange(next)
  }

  return (
    <div className="field attachment-picker">
      <span className="attachment-picker-label" id={`${id}-label`}>
        {label}
        {optional && <span className="field-optional"> (facultatif)</span>}
      </span>
      {files.length > 0 && (
        <ul className="attachments" aria-labelledby={`${id}-label`}>
          {files.map((file, index) => (
            <li key={`${file.name}-${index}`} className="attachment">
              <FileIcon className="attachment-icon" />
              <div className="attachment-body">
                <span className="attachment-name">{file.name}</span>
                <span className="attachment-meta">{formatSize(file.size)}</span>
              </div>
              <button
                type="button"
                className="icon-button"
                aria-label={`Retirer ${file.name}`}
                onClick={() => onChange(files.filter((_, position) => position !== index))}
              >
                <CloseIcon />
              </button>
            </li>
          ))}
        </ul>
      )}
      {files.length < max && (
        <label className="button-secondary attachment-add">
          <PlusIcon />
          {files.length === 0 ? 'Choisir un fichier' : 'Ajouter un autre fichier'}
          <input
            type="file"
            className="visually-hidden"
            accept={accept}
            multiple={max - files.length > 1}
            onChange={handleChange}
            aria-describedby={`${id}-hint`}
          />
        </label>
      )}
      <p id={`${id}-hint`} className="field-hint">
        {rules}
      </p>
      {problems.map((problem) => (
        <p key={problem} className="field-error" role="alert">
          {problem}
        </p>
      ))}
    </div>
  )
}
