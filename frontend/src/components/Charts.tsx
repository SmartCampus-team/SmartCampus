// Graphiques des tableaux de bord (SC-61, réutilisés par SC-63) : Recharts, une seule teinte (le bleu
// SmartCampus, validé : contraste ≥ 3:1 sur fond blanc), barres fines (≤ 24 px) arrondies côté valeur et
// droites côté axe, grille en filets, info-bulle au survol et au clavier. Les textes gardent les couleurs
// de texte, jamais celle des barres. Chaque graphique a sa vue tableau dans la page.

import type { ReactNode } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from 'recharts'
import './Charts.css'

export const CHART_BLUE = '#1d5bd8' // --sc-blue
const GRID = '#e3e9f3' // --sc-line-soft
const AXIS = '#d5dde9' // --sc-line
const TICK = { fill: '#5a6a82', fontSize: 12 } // --sc-muted
const BAR_SIZE = 18
const ROW_HEIGHT = 34

export interface ChartDatum {
  name: string // libellé de la catégorie (axe)
  value: number
  detail?: string // ligne secondaire de l'info-bulle
}

const PERCENT = new Intl.NumberFormat('fr-FR', { style: 'percent', maximumFractionDigits: 1 })
const NUMBER = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 })

/** 0,125 → « 12,5 % » */
export function formatPercent(value: number): string {
  return PERCENT.format(value)
}

/** 18,5 → « 18,5 » */
export function formatNumber(value: number): string {
  return NUMBER.format(value)
}

/** Info-bulle : la valeur d'abord, en gras ; la catégorie et le détail ensuite. */
function ChartTooltip({
  active,
  payload,
  format,
}: TooltipContentProps<number, string> & { format: (value: number) => string }) {
  const datum = payload?.[0]?.payload as ChartDatum | undefined
  if (!active || !datum) return null
  return (
    <div className="chart-tooltip">
      <strong>{format(datum.value)}</strong>
      <span>{datum.name}</span>
      {datum.detail && <span>{datum.detail}</span>}
    </div>
  )
}

interface ChartProps {
  data: ChartDatum[]
  format: (value: number) => string // valeur affichée (axe, info-bulle, étiquette)
  label: string // titre du graphique pour les lecteurs d'écran (élément <title> du SVG)
  max?: number // borne haute de l'axe des valeurs (sinon : la plus grande valeur)
}

// Borne haute « ronde » de l'axe et pas des graduations : 0,063 → 0 à 8 % par 2 % ; 29,5 → 0 à 30 par 5
const NICE_SCALES: Array<[number, number]> = [
  [1, 0.2],
  [2, 0.5],
  [2.5, 0.5],
  [5, 1],
  [10, 2],
]

function axisTicks(data: ChartDatum[], max?: number): number[] {
  const top = max ?? Math.max(0, ...data.map((item) => item.value))
  if (top <= 0) return [0, 0.25, 0.5, 0.75, 1]
  const scale = 10 ** Math.floor(Math.log10(top))
  const [bound, step] = NICE_SCALES.find(([candidate]) => candidate * scale >= top - 1e-9) ?? NICE_SCALES[4]
  const count = Math.round(bound / step)
  return Array.from({ length: count + 1 }, (_, index) => Number((index * step * scale).toPrecision(6)))
}

/** Barres horizontales classées, la plus grande en haut ; la valeur s'écrit au bout de chaque barre. */
export function RankedBars({ data, format, label, max }: ChartProps) {
  const height = data.length * ROW_HEIGHT + 36
  const ticks = axisTicks(data, max)
  // Largeur des libellés de l'axe : sur une ligne, sans être coupés
  const labelWidth = Math.min(150, Math.max(48, ...data.map((item) => item.name.length * 8 + 16)))
  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, bottom: 4, left: 4 }} title={label}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis
            type="number"
            domain={[0, ticks[ticks.length - 1]]}
            ticks={ticks}
            tickFormatter={format}
            tick={TICK}
            stroke={AXIS}
            tickLine={false}
          />
          <YAxis type="category" dataKey="name" width={labelWidth} tick={TICK} stroke={AXIS} tickLine={false} />
          <Tooltip
            cursor={{ fill: '#f1f5fb' }}
            content={(props) => <ChartTooltip {...(props as TooltipContentProps<number, string>)} format={format} />}
          />
          <Bar dataKey="value" fill={CHART_BLUE} barSize={BAR_SIZE} radius={[0, 4, 4, 0]} isAnimationActive={false}>
            <LabelList dataKey="value" position="right" formatter={(value) => format(Number(value))} {...TICK} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Colonnes dans l'ordre du temps (une par semaine) ; les valeurs se lisent sur l'axe et au survol. */
export function TimeColumns({ data, format, label, max }: ChartProps) {
  const ticks = axisTicks(data, max)
  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: 0 }} title={label}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="name" tick={TICK} stroke={AXIS} tickLine={false} interval="preserveStartEnd" />
          <YAxis
            domain={[0, ticks[ticks.length - 1]]}
            ticks={ticks}
            tickFormatter={format}
            tick={TICK}
            stroke={AXIS}
            tickLine={false}
            width={48}
          />
          <Tooltip
            cursor={{ fill: '#f1f5fb' }}
            content={(props) => <ChartTooltip {...(props as TooltipContentProps<number, string>)} format={format} />}
          />
          <Bar dataKey="value" fill={CHART_BLUE} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Carte d'un graphique : titre (ce qu'il montre), sous-titre ou précaution, puis le graphique. */
export function ChartCard({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="panel chart-card">
      <h2>{title}</h2>
      {note && <p className="chart-note">{note}</p>}
      {children}
    </section>
  )
}

/** Indicateur chiffré : libellé, valeur, précision. */
export function StatTile({
  label,
  value,
  hint,
  muted,
}: {
  label: string
  value: string
  hint?: string
  muted?: boolean
}) {
  return (
    <div className={muted ? 'stat-tile is-muted' : 'stat-tile'}>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  )
}
