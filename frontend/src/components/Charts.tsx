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


export { default as StatTile } from './StatTile'

export const CHART_BLUE = '#1d5bd8' 
const GRID = '#e3e9f3' 
const AXIS = '#d5dde9' 
const TICK = { fill: '#5a6a82', fontSize: 12 } 
const BAR_SIZE = 18
const ROW_HEIGHT = 34

export interface ChartDatum {
  name: string 
  value: number
  detail?: string 
}

const PERCENT = new Intl.NumberFormat('fr-FR', { style: 'percent', maximumFractionDigits: 1 })
const NUMBER = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 })


export function formatPercent(value: number): string {
  return PERCENT.format(value)
}


export function formatNumber(value: number): string {
  return NUMBER.format(value)
}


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
  format: (value: number) => string 
  label: string 
  max?: number 
  integer?: boolean 
}


const NICE_SCALES: Array<[number, number]> = [
  [1, 0.2],
  [2, 0.5],
  [2.5, 0.5],
  [5, 1],
  [10, 2],
]

function axisTicks(data: ChartDatum[], max?: number, integer = false): number[] {
  const top = max ?? Math.max(0, ...data.map((item) => item.value))
  if (top <= 0) return integer ? [0, 1] : [0, 0.25, 0.5, 0.75, 1]
  const scale = 10 ** Math.floor(Math.log10(top))
  const [bound, step] = NICE_SCALES.find(([candidate]) => candidate * scale >= top - 1e-9) ?? NICE_SCALES[4]
 
  const tick = integer ? Math.max(1, step * scale) : step * scale
  const count = Math.round((bound * scale) / tick)
  return Array.from({ length: count + 1 }, (_, index) => Number((index * tick).toPrecision(6)))
}


export function RankedBars({ data, format, label, max, integer }: ChartProps) {
  const height = data.length * ROW_HEIGHT + 36
  const ticks = axisTicks(data, max, integer)
  
  const labelWidth = Math.min(200, Math.max(48, ...data.map((item) => item.name.length * 7 + 16)))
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


export function ChartCard({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="panel chart-card">
      <h2>{title}</h2>
      {note && <p className="chart-note">{note}</p>}
      {children}
    </section>
  )
}
