import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { fetchRoomQrCodes, type RoomQr } from '../api/rooms'
import type { Session } from '../auth/session'
import { ChevronLeftIcon, QrCodeIcon } from '../components/icons'
import { Link, navigate, withQuery, type Location } from '../router'
import './RoomQrCodesPage.css'

export const QR_CODES_PATH = '/gestion/salles/qr-codes'

export function qrCodesPath(roomId?: number): string {
  return withQuery(QR_CODES_PATH, { salle: roomId })
}

function isLocal(url: string): boolean {
  return ['localhost', '127.0.0.1'].includes(new URL(url).hostname)
}

export default function RoomQrCodesPage({ session, location }: { session: Session; location: Location }) {
  const [codes, setCodes] = useState<RoomQr[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const selected = Number(location.query.get('salle')) || 0

  useEffect(() => {
    fetchRoomQrCodes(session)
      .then((list) => {
        setCodes(list)
        setError(null)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [session])

  const visible = (codes ?? []).filter((code) => !selected || code.room_id === selected)

  return (
    <div className="qr-page">
      <Link to="/gestion/salles" className="back-link">
        <ChevronLeftIcon />
        Retour à la gestion des salles
      </Link>
      <header className="page-head">
        <div>
          <h1>QR codes des salles</h1>
          <p>Imprimez et affichez chaque QR code à l'entrée de sa salle : le scan ouvre sa fiche et son planning.</p>
        </div>
        <button
          type="button"
          className="button-primary"
          onClick={() => window.print()}
          disabled={visible.length === 0}
        >
          <QrCodeIcon />
          Imprimer
        </button>
      </header>

      <div className="toolbar">
        <div className="toolbar-filters">
          <div className="field">
            <label htmlFor="qr-room">Salle</label>
            <select
              id="qr-room"
              className="select"
              value={selected || ''}
              onChange={(event) => navigate(qrCodesPath(Number(event.target.value) || undefined), { replace: true })}
            >
              <option value="">Toutes les salles</option>
              {(codes ?? []).map((code) => (
                <option key={code.room_id} value={code.room_id}>
                  {code.code}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {codes === null && !error && <p className="loading">Génération des QR codes…</p>}
      {visible.length > 0 && isLocal(visible[0].url) && (
        <p className="notice notice-info qr-local">
          Ces QR codes ouvrent {new URL(visible[0].url).origin} : un téléphone ne peut pas joindre cette adresse. Avant
          d'imprimer, mettez l'adresse du site dans FRONTEND_URL (backend/.env) et relancez l'API.
        </p>
      )}

      <ul className="qr-grid">
        {visible.map((code) => (
          <li key={code.room_id} className="qr-card">
            <strong>Salle {code.code}</strong>
            <span>{code.building}</span>
            <img
              src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(code.svg)}`}
              alt={`QR code de la salle ${code.code}`}
            />
            <span>Scannez pour voir le planning et réserver</span>
            <span className="qr-url">{code.url}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
