

import type { Session } from '../auth/session'
import { apiJson } from './client'

export interface RuleSetting {
  key: string
  label: string
  description: string
  group: string 
  rule: string 
  kind: 'entier' | 'date'
  unit: string
  maximum: number | null
  value: string
  updated_at: string
}

export function fetchSettings(session: Session): Promise<RuleSetting[]> {
  return apiJson<RuleSetting[]>(session, '/api/settings')
}


export function updateSettings(session: Session, values: Record<string, string>): Promise<RuleSetting[]> {
  return apiJson<RuleSetting[]>(session, '/api/settings', 'PUT', { values })
}


export function settingProblem(setting: RuleSetting, value: string): string | null {
  const text = value.trim()
  if (setting.kind === 'date') return /^\d{4}-\d{2}-\d{2}$/.test(text) ? null : 'Choisissez une date.'
  if (!/^-?\d+$/.test(text)) return 'Saisissez un nombre entier.'
  const number = Number(text)
  if (number <= 0) return 'La valeur doit être supérieure à 0.'
  if (setting.maximum !== null && number > setting.maximum) return `Au plus ${setting.maximum} ${setting.unit}.`
  return null
}
