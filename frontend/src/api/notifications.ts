// Centre de notifications (SC-46, EF-NOTIF-05) : chacun ne reçoit que les siennes (filtre côté serveur).

import type { Session } from '../auth/session'
import { apiJson } from './client'

export interface AppNotification {
  id: number
  kind: string
  title: string
  body: string
  link: string | null // écran concerné : /reservations, /demandes/12…
  read_at: string | null
  created_at: string
}

export interface NotificationList {
  items: AppNotification[] // la plus récente d'abord
  unread: number
}

// Signal envoyé quand des notifications changent d'état : l'icône de la barre du haut se met à jour
export const NOTIFICATIONS_CHANGED = 'smartcampus:notifications'

export function notifyChanged(): void {
  window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
}

export function fetchNotifications(session: Session, limit = 50): Promise<NotificationList> {
  return apiJson<NotificationList>(session, `/api/notifications?limit=${limit}`)
}

export async function fetchUnreadCount(session: Session): Promise<number> {
  return (await apiJson<{ unread: number }>(session, '/api/notifications/unread-count')).unread
}

export function markNotificationRead(session: Session, id: number): Promise<AppNotification> {
  return apiJson<AppNotification>(session, `/api/notifications/${id}/read`, 'POST')
}

export async function markAllNotificationsRead(session: Session): Promise<void> {
  await apiJson<{ unread: number }>(session, '/api/notifications/read-all', 'POST')
}

/** « 10/12/2026 à 17:20 » */
export function formatNotificationDate(iso: string): string {
  const moment = new Date(iso)
  const time = moment.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  return `${moment.toLocaleDateString('fr-FR')} à ${time}`
}
