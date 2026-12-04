// Historique d'une demande (SC-39, EF-REQ-13, RG-13) : chaque changement de statut, le plus récent
// en haut, avec son auteur, sa date et son commentaire. Lecture seule : l'historique ne se modifie pas.

import { formatDateTime, REQUEST_STATUS_LABELS, type HistoryLine } from '../api/requests'
import { ROLE_LABELS } from '../auth/session'
import './RequestTimeline.css'

function title(line: HistoryLine): string {
  if (line.from_status === null) return 'Dépôt de la demande'
  return `${REQUEST_STATUS_LABELS[line.from_status]} → ${REQUEST_STATUS_LABELS[line.to_status]}`
}

export default function RequestTimeline({ history }: { history: HistoryLine[] }) {
  return (
    <ol className="timeline">
      {history.map((line) => (
        <li key={line.id} className={`timeline-item is-${line.to_status}`}>
          <span className="timeline-dot" aria-hidden="true" />
          <p className="timeline-title">{title(line)}</p>
          <p className="timeline-meta">
            <time dateTime={line.created_at}>{formatDateTime(line.created_at)}</time> · {line.author.full_name} (
            {ROLE_LABELS[line.author.role]})
          </p>
          {line.comment && <p className="timeline-comment">{line.comment}</p>}
        </li>
      ))}
    </ol>
  )
}
