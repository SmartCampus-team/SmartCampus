

import { REQUEST_STATUS_LABELS, type RequestStatus } from '../api/requests'
import './RequestStatusBadge.css'

export default function RequestStatusBadge({ status }: { status: RequestStatus }) {
  return (
    <span className={`badge request-status is-${status}`}>
      <span className="request-status-dot" aria-hidden="true" />
      {REQUEST_STATUS_LABELS[status]}
    </span>
  )
}
