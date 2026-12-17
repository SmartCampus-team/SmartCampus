// Icône des notifications dans la barre du haut (SC-46) : le nombre de non lues, rafraîchi chaque
// minute, au retour sur l'onglet et après chaque lecture ; un clic ouvre le centre de notifications.

import { useEffect, useState } from 'react'
import { fetchUnreadCount, NOTIFICATIONS_CHANGED } from '../api/notifications'
import type { Session } from '../auth/session'
import { Link } from '../router'
import { BellIcon } from './icons'
import './NotificationBell.css'

const REFRESH_MS = 60_000

export default function NotificationBell({ session, active }: { session: Session; active: boolean }) {
  const [unread, setUnread] = useState(0)

  useEffect(() => {
    let alive = true
    const refresh = () => {
      fetchUnreadCount(session)
        .then((count) => alive && setUnread(count))
        .catch(() => {
          // Compteur non rafraîchi : l'ancien reste affiché
        })
    }
    refresh()
    const timer = window.setInterval(refresh, REFRESH_MS)
    window.addEventListener('focus', refresh)
    window.addEventListener(NOTIFICATIONS_CHANGED, refresh)
    return () => {
      alive = false
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      window.removeEventListener(NOTIFICATIONS_CHANGED, refresh)
    }
  }, [session])

  const label = unread === 0 ? 'Notifications' : `Notifications : ${unread} non lue${unread > 1 ? 's' : ''}`
  return (
    <Link
      to="/notifications"
      className={active ? 'notification-bell is-active' : 'notification-bell'}
      aria-label={label}
      aria-current={active ? 'page' : undefined}
      title={label}
    >
      <BellIcon />
      {unread > 0 && (
        <span className="notification-count" aria-hidden="true">
          {unread > 99 ? '99+' : unread}
        </span>
      )}
    </Link>
  )
}
