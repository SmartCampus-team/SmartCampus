import { useState } from 'react'
import { errorMessage } from '../api/client'
import { DownloadIcon } from './icons'

interface Props {
  onExport: () => Promise<void>
  onError: (message: string) => void
}

export default function ExportButton({ onExport, onError }: Props) {
  const [busy, setBusy] = useState(false)

  async function handleClick() {
    setBusy(true)
    try {
      await onExport()
    } catch (err) {
      onError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <button type="button" className="button-secondary" onClick={handleClick} disabled={busy}>
      <DownloadIcon />
      {busy ? 'Export…' : 'Exporter en CSV'}
    </button>
  )
}
