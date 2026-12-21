

import type { Session } from '../auth/session'
import { withQuery } from '../router'
import { apiJson } from './client'
import type { Room } from './rooms'

export type PlanningView = 'day' | 'week'

export interface PlanningEntry {
  kind: 'reservation' | 'blocage'
  id: number
  day: string 
  start: string 
  end: string
  label: string 
  status: 'confirmee' | 'en_attente' | 'terminee' | null 
  detail: string | null 
  holder_name: string | null
  mine: boolean
}

export interface Planning {
  room: Room
  view: PlanningView
  days: string[]
  opening: string
  closing: string
  slot_minutes: number
  entries: PlanningEntry[]
}

export function fetchPlanning(session: Session, roomId: number, date: string, view: PlanningView): Promise<Planning> {
  return apiJson<Planning>(session, withQuery(`/api/rooms/${roomId}/planning`, { date, view }))
}
