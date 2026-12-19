// Photo d'un incident (SC-55) : lue par l'API avec le jeton de la session, jamais par une adresse publique,
// puis affichée dans une fenêtre. Seuls l'auteur du signalement et le gestionnaire des salles y ont accès.

import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { fetchIncidentPhoto, type Incident } from '../api/incidents'
import type { Session } from '../auth/session'
import Dialog from './Dialog'
import { CameraIcon } from './icons'

export default function IncidentPhoto({ session, incident }: { session: Session; incident: Incident }) {
  const [open, setOpen] = useState(false)
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    let active = true
    let current: string | null = null
    fetchIncidentPhoto(session, incident.id)
      .then((next) => {
        if (!active) URL.revokeObjectURL(next)
        else setUrl((current = next))
      })
      .catch((err) => active && setError(errorMessage(err)))
    return () => {
      active = false
      if (current) URL.revokeObjectURL(current)
      setUrl(null)
      setError(null)
    }
  }, [session, incident.id, open])

  return (
    <>
      <button type="button" className="button-secondary" onClick={() => setOpen(true)}>
        <CameraIcon />
        Voir la photo
      </button>
      {open && (
        <Dialog
          open
          title={`Photo de l'incident n°${incident.id}`}
          description={`Salle ${incident.room_code}`}
          onClose={() => setOpen(false)}
          onSubmit={(event) => {
            event.preventDefault()
            setOpen(false)
          }}
          footer={
            <button type="submit" className="button-secondary" data-autofocus>
              Fermer
            </button>
          }
        >
          {error && (
            <p className="notice notice-error" role="alert">
              {error}
            </p>
          )}
          {!error && !url && <p className="loading">Chargement de la photo…</p>}
          {url && (
            <img className="incident-photo" src={url} alt={`Photo jointe au signalement : ${incident.description}`} />
          )}
        </Dialog>
      )}
    </>
  )
}
