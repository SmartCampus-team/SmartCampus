// Paramètres des règles de gestion (SC-59, EF-ADMIN-01, RG-03 à RG-07, RG-17) : chaque règle et sa valeur,
// par domaine. Une valeur nulle ou négative est refusée ; une nouvelle valeur s'applique à l'action
// suivante, sans redémarrer l'application, et l'ancienne et la nouvelle valeur sont écrites dans AuditLog.
// Réservé à l'administrateur. Adresse : #/admin/parametres

import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { formatDateTime } from '../api/requests'
import { fetchSettings, settingProblem, updateSettings, type RuleSetting } from '../api/settings'
import type { Session } from '../auth/session'
import { SettingsIcon } from '../components/icons'
import './SettingsPage.css'

export const SETTINGS_PATH = '/admin/parametres'

/** « … à l'avance (RG-04) » → « … à l'avance » : la règle est déjà affichée à côté */
function withoutReference(description: string): string {
  return description.replace(/\s*\((RG|SC)-[^)]*\)$/, '')
}

export default function SettingsPage({ session }: { session: Session }) {
  const [settings, setSettings] = useState<RuleSetting[] | null>(null)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    fetchSettings(session)
      .then((result) => {
        setSettings(result)
        setDrafts(Object.fromEntries(result.map((item) => [item.key, item.value])))
      })
      .catch((err) => setError(errorMessage(err)))
  }, [session])

  const groups = useMemo(() => {
    const result = new Map<string, RuleSetting[]>()
    for (const setting of settings ?? []) result.set(setting.group, [...(result.get(setting.group) ?? []), setting])
    return [...result.entries()]
  }, [settings])

  const changed = (settings ?? []).filter((item) => (drafts[item.key] ?? '').trim() !== item.value)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)
    setError(null)
    const found: Record<string, string> = {}
    for (const setting of changed) {
      const problem = settingProblem(setting, drafts[setting.key] ?? '')
      if (problem) found[setting.key] = problem
    }
    setErrors(found)
    if (Object.keys(found).length > 0 || changed.length === 0) return

    setBusy(true)
    try {
      const values = Object.fromEntries(changed.map((item) => [item.key, drafts[item.key].trim()]))
      const result = await updateSettings(session, values)
      setSettings(result)
      setDrafts(Object.fromEntries(result.map((item) => [item.key, item.value])))
      setMessage(
        `${changed.length} paramètre${changed.length > 1 ? 's' : ''} enregistré${changed.length > 1 ? 's' : ''} : ` +
          "la nouvelle valeur s'applique dès la prochaine action, sans redémarrage.",
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  function reset() {
    setDrafts(Object.fromEntries((settings ?? []).map((item) => [item.key, item.value])))
    setErrors({})
    setMessage(null)
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Paramètres</h1>
          <p>
            Valeurs des règles de gestion. Une modification s'applique tout de suite et reste tracée dans l'historique.
          </p>
        </div>
      </header>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="notice notice-success" role="status">
          {message}
        </p>
      )}
      {settings === null && !error && <p className="loading">Chargement des paramètres…</p>}

      {settings !== null && (
        <form className="settings-form" onSubmit={handleSubmit} noValidate>
          {groups.map(([group, items]) => (
            <fieldset key={group} className="panel settings-group">
              <legend>
                <SettingsIcon />
                {group}
              </legend>
              {items.map((setting) => {
                const id = `setting-${setting.key}`
                const fieldError = errors[setting.key]
                return (
                  <div key={setting.key} className="setting-row">
                    <div className="setting-text">
                      <label htmlFor={id}>{setting.label}</label>
                      <p id={`${id}-hint`} className="field-hint">
                        <span className="setting-rule">{setting.rule}</span> {withoutReference(setting.description)}
                      </p>
                      <p className="setting-updated">Modifié le {formatDateTime(setting.updated_at)}</p>
                    </div>
                    <div className="setting-value">
                      <div className="setting-input">
                        <input
                          id={id}
                          className="input"
                          type={setting.kind === 'date' ? 'date' : 'number'}
                          inputMode={setting.kind === 'date' ? undefined : 'numeric'}
                          min={setting.kind === 'date' ? undefined : 1}
                          max={setting.maximum ?? undefined}
                          value={drafts[setting.key] ?? ''}
                          onChange={(event) => {
                            setDrafts({ ...drafts, [setting.key]: event.target.value })
                            if (fieldError) setErrors({ ...errors, [setting.key]: '' })
                          }}
                          aria-invalid={!!fieldError}
                          aria-describedby={fieldError ? `${id}-error ${id}-hint` : `${id}-hint`}
                        />
                        {setting.unit && <span className="setting-unit">{setting.unit}</span>}
                      </div>
                      {fieldError && (
                        <p id={`${id}-error`} className="field-error">
                          {fieldError}
                        </p>
                      )}
                    </div>
                  </div>
                )
              })}
            </fieldset>
          ))}
          <div className="form-actions settings-actions">
            <span className="settings-changes" aria-live="polite">
              {changed.length === 0
                ? 'Aucune modification.'
                : `${changed.length} modification${changed.length > 1 ? 's' : ''} non enregistrée${changed.length > 1 ? 's' : ''}.`}
            </span>
            <button type="button" className="button-secondary" onClick={reset} disabled={busy || changed.length === 0}>
              Annuler les modifications
            </button>
            <button type="submit" className="button-primary" disabled={busy || changed.length === 0}>
              {busy ? 'Enregistrement…' : 'Enregistrer'}
            </button>
          </div>
        </form>
      )}
    </>
  )
}
