// Commentaires du gestionnaire sur un incident (SC-56, EF-INCID-02) : l'auteur du signalement les lit
// dans « Mes signalements » ; le gestionnaire les retrouve sur sa liste.

import type { IncidentComment } from '../api/incidents'
import { formatDateTime } from '../api/requests'

export default function IncidentComments({ comments }: { comments: IncidentComment[] }) {
  if (comments.length === 0) return <p className="incident-no-comment">Pas encore de commentaire du gestionnaire.</p>
  return (
    <ol className="incident-comments">
      {comments.map((comment) => (
        <li key={comment.id} className="incident-comment">
          <p className="incident-comment-meta">
            {comment.author_name} · {formatDateTime(comment.created_at)}
          </p>
          <p className="incident-comment-body">{comment.body}</p>
        </li>
      ))}
    </ol>
  )
}
