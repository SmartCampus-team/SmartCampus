// Centre de notifications (SC-46, EF-NOTIF-05) : les plus récentes en premier, chacune avec un lien
// vers la réservation ou la demande concernée. L'ouvrir la marque lue ; « Tout marquer comme lu »
// les marque toutes. Adresse : #/notifications

import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import {
  fetchNotifications,
  formatNotificationDate,
  markAllNotificationsRead,
  markNotificationRead,
  notifyChanged,
  type AppNotification,
  type NotificationList,
} from '../api/notifications'
import type { Session } from '../auth/session'
import { BellIcon, CheckIcon } from '../components/icons'
import { navigate } from '../router'
import './NotificationsPage.css'

export default function NotificationsPage({ session }: { session: Session }) {
  const [list, setList] = useState<NotificationList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    return fetchNotifications(session)
      .then((result) => {
        setList(result)
        setError(null)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [session])

  useEffect(() => {
    load()
  }, [load])

  async function open(notification: AppNotification) {
    try {
      if (!notification.read_at) {
        await markNotificationRead(session, notification.id)
        notifyChanged()
      }
      if (notification.link) navigate(notification.link)
      else await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function readAll() {
    setBusy(true)
    try {
      await markAllNotificationsRead(session)
      notifyChanged()
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Notifications</h1>
          <p>Ce qui arrive à vos réservations, à vos demandes et à vos signalements, les plus récentes en premier.</p>
        </div>
        {list && list.unread > 0 && (
          <button type="button" className="button-secondary" onClick={readAll} disabled={busy}>
            <CheckIcon />
            Tout marquer comme lu
          </button>
        )}
      </header>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {list === null && !error && <p className="loading">Chargement des notifications…</p>}

      {list !== null && list.items.length === 0 && (
        <div className="empty-state">
          <BellIcon className="empty-icon" />
          <p>Aucune notification pour le moment.</p>
        </div>
      )}

      {list !== null && list.items.length > 0 && (
        <>
          <p className="notifications-summary">
            {list.unread === 0
              ? 'Tout est lu.'
              : `${list.unread} notification${list.unread > 1 ? 's' : ''} non lue${list.unread > 1 ? 's' : ''}.`}
          </p>
          <ul className="notifications">
            {list.items.map((notification) => (
              <li key={notification.id}>
                <button
                  type="button"
                  className={notification.read_at ? 'notification' : 'notification is-unread'}
                  onClick={() => open(notification)}
                >
                  <span className="notification-dot" aria-hidden="true" />
                  <span className="notification-text">
                    <span className="notification-title">
                      {notification.title}
                      {!notification.read_at && <span className="visually-hidden"> (non lue)</span>}
                    </span>
                    <span className="notification-body">{notification.body}</span>
                    <time className="notification-date" dateTime={notification.created_at}>
                      {formatNotificationDate(notification.created_at)}
                    </time>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}
