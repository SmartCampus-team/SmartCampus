// Paramètres des règles de gestion (SC-59, EF-ADMIN-01) : l'administrateur lit et modifie les valeurs ;
// elles s'appliquent à l'action suivante, sans redémarrage, et chaque modification est tracée.

import type { Session } from '../auth/session'
import { apiJson } from './client'

export interface RuleSetting {
  key: string
  label: string
  description: string
  group: string // « Réservations des salles » ou « Demandes administratives »
  rule: string // RG-04…
  kind: 'entier' | 'date'
  unit: string
  maximum: number | null
  value: string
  updated_at: string
}

export function fetchSettings(session: Session): Promise<RuleSetting[]> {
  return apiJson<RuleSetting[]>(session, '/api/settings')
}

/** Enregistre seulement les valeurs envoyées, toutes ou aucune ; renvoie tous les paramètres à jour. */
export function updateSettings(session: Session, values: Record<string, string>): Promise<RuleSetting[]> {
  return apiJson<RuleSetting[]>(session, '/api/settings', 'PUT', { values })
}

/** Raison du refus d'une valeur avant l'envoi ; null si elle peut partir. L'API fait les mêmes contrôles. */
export function settingProblem(setting: RuleSetting, value: string): string | null {
  const text = value.trim()
  if (setting.kind === 'date') return /^\d{4}-\d{2}-\d{2}$/.test(text) ? null : 'Choisissez une date.'
  if (!/^-?\d+$/.test(text)) return 'Saisissez un nombre entier.'
  const number = Number(text)
  if (number <= 0) return 'La valeur doit être supérieure à 0.'
  if (setting.maximum !== null && number > setting.maximum) return `Au plus ${setting.maximum} ${setting.unit}.`
  return null
}
