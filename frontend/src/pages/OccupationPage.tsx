// Tableau de bord d'occupation (SC-61, EF-ADMIN-03, RG-06) : taux d'occupation global, par semaine, par
// bâtiment et par salle, classement des salles les plus demandées, taux de non-présentation (« non
// disponible » tant que le check-in de SC-10 n'est pas livré). Taux = heures réservées (confirmées ou
// terminées) ÷ 72 h par salle et par semaine. Filtres en une ligne au-dessus de tout ce qu'ils règlent.
// Réservé au gestionnaire. Adresse : #/gestion/occupation?debut=…&semaines=4&batiment=…

import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { ROOM_TYPE_LABELS } from '../api/rooms'
import { fetchOccupation, WEEK_CHOICES, type Occupation, type OccupationFilters } from '../api/stats'
import type { Session } from '../auth/session'
import { ChartCard, formatNumber, formatPercent, RankedBars, StatTile, TimeColumns } from '../components/Charts'
import { ChevronLeftIcon, SearchIcon } from '../components/icons'
import { formatLongDate, isValidIsoDate } from '../dates'
import { Link, navigate, withQuery, type Location } from '../router'
import './OccupationPage.css'

export const OCCUPATION_PATH = '/gestion/occupation'
const TOP_ROOMS = 10

function filtersFromQuery(query: URLSearchParams): OccupationFilters {
  const start = query.get('debut') ?? ''
  const weeks = Number(query.get('semaines'))
  return {
    start: isValidIsoDate(start) ? start : '',
    weeks: WEEK_CHOICES.includes(weeks) ? weeks : 4,
    building: query.get('batiment') ?? '',
  }
}

function occupationPath(filters: OccupationFilters): string {
  return withQuery(OCCUPATION_PATH, {
    debut: filters.start,
    semaines: filters.weeks === 4 ? undefined : filters.weeks,
    batiment: filters.building,
  })
}

/** « 07/12 » : lundi d'une semaine, sur l'axe */
function shortDay(iso: string): string {
  const [, month, day] = iso.split('-')
  return `${day}/${month}`
}

export default function OccupationPage({ session, location }: { session: Session; location: Location }) {
  const applied = useMemo(() => filtersFromQuery(location.query), [location.query])
  const [form, setForm] = useState(applied)
  const [data, setData] = useState<Occupation | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => setForm(applied), [applied])

  useEffect(() => {
    let active = true
    setLoading(true)
    fetchOccupation(session, applied)
      .then((result) => {
        if (!active) return
        setData(result)
        setError(null)
      })
      .catch((err) => active && setError(errorMessage(err)))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [session, applied])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    navigate(occupationPath(form), { replace: true })
  }

  const top = data?.rooms[0]
  const weekData = (data?.weeks ?? []).map((week) => ({
    name: shortDay(week.week_start),
    value: week.rate,
    detail: `Semaine du ${formatLongDate(week.week_start).toLowerCase()} · ${formatNumber(week.booked_hours)} h réservées`,
  }))
  const buildingData = (data?.buildings ?? []).map((building) => ({
    name: building.building,
    value: building.rate,
    detail: `${building.rooms} salle${building.rooms > 1 ? 's' : ''} · ${formatNumber(building.booked_hours)} h réservées`,
  }))
  const roomData = (data?.rooms ?? []).slice(0, TOP_ROOMS).map((room) => ({
    name: room.code,
    value: room.rate,
    detail: `${room.building} · ${room.bookings} réservation${room.bookings > 1 ? 's' : ''} · ${formatNumber(room.booked_hours)} h`,
  }))

  return (
    <>
      <Link to="/gestion/salles" className="back-link">
        <ChevronLeftIcon />
        Retour à la gestion des salles
      </Link>
      <header className="page-head">
        <div>
          <h1>Tableau de bord d'occupation</h1>
          <p>
            Taux d'occupation = heures réservées (confirmées ou terminées) ÷ heures ouvrables, soit{' '}
            {data?.hours_per_room_week ?? 72} h par salle et par semaine (08:00-20:00, du lundi au samedi).
          </p>
        </div>
      </header>

      <form className="panel occupation-filters" onSubmit={handleSubmit} aria-label="Période et bâtiment">
        <div className="field">
          <label htmlFor="occupation-start">Semaine du</label>
          <input
            id="occupation-start"
            className="input"
            type="date"
            value={form.start}
            onChange={(event) => setForm({ ...form, start: event.target.value })}
            aria-describedby="occupation-start-hint"
          />
          <p id="occupation-start-hint" className="field-hint">
            Vide : la semaine en cours et les précédentes.
          </p>
        </div>
        <div className="field">
          <label htmlFor="occupation-weeks">Période</label>
          <select
            id="occupation-weeks"
            className="select"
            value={form.weeks}
            onChange={(event) => setForm({ ...form, weeks: Number(event.target.value) })}
          >
            {WEEK_CHOICES.map((weeks) => (
              <option key={weeks} value={weeks}>
                {weeks} semaine{weeks > 1 ? 's' : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="occupation-building">Bâtiment</label>
          <select
            id="occupation-building"
            className="select"
            value={form.building}
            onChange={(event) => setForm({ ...form, building: event.target.value })}
          >
            <option value="">Tous les bâtiments</option>
            {data?.building_options.map((building) => (
              <option key={building} value={building}>
                {building}
              </option>
            ))}
          </select>
        </div>
        <div className="occupation-filters-actions">
          <button type="submit" className="button-primary">
            <SearchIcon />
            Afficher
          </button>
        </div>
      </form>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {data === null && !error && <p className="loading">Calcul de l'occupation…</p>}

      {data !== null && (
        <div className={loading ? 'occupation is-refreshing' : 'occupation'} aria-busy={loading}>
          <p className="occupation-period">
            Du {formatLongDate(data.period_start).toLowerCase()} au {formatLongDate(data.period_end).toLowerCase()} ·{' '}
            {data.room_count} salle{data.room_count > 1 ? 's' : ''}
            {data.building ? ` · ${data.building}` : ''}
          </p>

          <div className="stat-tiles">
            <StatTile
              label="Taux d'occupation"
              value={formatPercent(data.rate)}
              hint={`${formatNumber(data.booked_hours)} h réservées sur ${formatNumber(data.available_hours)} h ouvrables`}
            />
            <StatTile
              label="Salle la plus demandée"
              value={top && top.booked_hours > 0 ? top.code : '—'}
              hint={
                top && top.booked_hours > 0
                  ? `${formatPercent(top.rate)} · ${formatNumber(top.booked_hours)} h réservées`
                  : 'Aucune réservation sur la période'
              }
            />
            <StatTile
              label="Taux de non-présentation"
              value={
                data.no_show.available && data.no_show.rate !== null
                  ? formatPercent(data.no_show.rate)
                  : 'Non disponible'
              }
              hint={data.no_show.available ? undefined : (data.no_show.message ?? undefined)}
              muted={!data.no_show.available}
            />
          </div>

          <div className="chart-grid">
            <ChartCard title="Taux d'occupation par semaine" note="Toutes les salles de la sélection, lundi au samedi.">
              <TimeColumns data={weekData} format={formatPercent} label="Taux d'occupation par semaine" />
            </ChartCard>
            <ChartCard title="Taux d'occupation par bâtiment" note="Du plus occupé au moins occupé.">
              {buildingData.length > 0 ? (
                <RankedBars data={buildingData} format={formatPercent} label="Taux d'occupation par bâtiment" />
              ) : (
                <p className="chart-empty">Aucune salle.</p>
              )}
            </ChartCard>
          </div>

          <ChartCard
            title="Salles les plus demandées"
            note={`Taux d'occupation sur la période${data.rooms.length > TOP_ROOMS ? `, les ${TOP_ROOMS} premières` : ''}.`}
          >
            {roomData.length > 0 ? (
              <RankedBars data={roomData} format={formatPercent} label="Salles les plus demandées" />
            ) : (
              <p className="chart-empty">Aucune salle.</p>
            )}
          </ChartCard>

          <section className="occupation-table" aria-labelledby="occupation-table-title">
            <h2 id="occupation-table-title">Taux d'occupation par salle et par semaine</h2>
            <div className="table-wrap">
              <table className="data-table chart-table">
                <thead>
                  <tr>
                    <th scope="col">Salle</th>
                    <th scope="col">Bâtiment</th>
                    <th scope="col" className="is-number">
                      Réservations
                    </th>
                    <th scope="col" className="is-number">
                      Heures
                    </th>
                    <th scope="col" className="is-number">
                      Période
                    </th>
                    {data.weeks.map((week) => (
                      <th key={week.week_start} scope="col" className="is-number">
                        Sem. {shortDay(week.week_start)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.rooms.map((room) => (
                    <tr key={room.room_id}>
                      <th scope="row" className="cell-strong">
                        <Link to={`/salles/${room.room_id}`}>{room.code}</Link>
                        <span className="cell-muted occupation-type">{ROOM_TYPE_LABELS[room.room_type]}</span>
                      </th>
                      <td>{room.building}</td>
                      <td className="is-number">{room.bookings}</td>
                      <td className="is-number">{formatNumber(room.booked_hours)}</td>
                      <td className="is-number cell-strong">{formatPercent(room.rate)}</td>
                      {room.weekly_rates.map((value, index) => (
                        <td key={data.weeks[index].week_start} className="is-number">
                          {formatPercent(value)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </>
  )
}
