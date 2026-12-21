

import type { Session } from '../auth/session'
import { apiJson } from './client'
import type { Room } from './rooms'

export type EquipmentCategory = 'audiovisuel' | 'informatique' | 'mobilier' | 'confort' | 'accessibilite'

export const EQUIPMENT_CATEGORY_LABELS: Record<EquipmentCategory, string> = {
  audiovisuel: 'Audiovisuel',
  informatique: 'Informatique',
  mobilier: 'Mobilier',
  confort: 'Confort',
  accessibilite: 'Accessibilité',
}

export const EQUIPMENT_CATEGORIES = Object.keys(EQUIPMENT_CATEGORY_LABELS) as EquipmentCategory[]

export interface Equipment {
  id: number
  label: string
  category: EquipmentCategory
}

export interface CatalogueItem extends Equipment {
  room_count: number // salles non archivées équipées
}

export interface EquipmentInput {
  label: string
  category: EquipmentCategory
}

export function fetchEquipment(session: Session): Promise<CatalogueItem[]> {
  return apiJson<CatalogueItem[]>(session, '/api/equipment')
}

export function createEquipment(session: Session, input: EquipmentInput): Promise<Equipment> {
  return apiJson<Equipment>(session, '/api/equipment', 'POST', input)
}

export function updateEquipment(session: Session, id: number, input: Partial<EquipmentInput>): Promise<Equipment> {
  return apiJson<Equipment>(session, `/api/equipment/${id}`, 'PATCH', input)
}


export function setRoomEquipment(session: Session, roomId: number, equipmentIds: number[]): Promise<Room> {
  return apiJson<Room>(session, `/api/rooms/${roomId}/equipment`, 'PUT', { equipment_ids: equipmentIds })
}


export function sortByLabel<T extends Equipment>(items: T[]): T[] {
  return [...items].sort((a, b) => a.label.localeCompare(b.label, 'fr'))
}
