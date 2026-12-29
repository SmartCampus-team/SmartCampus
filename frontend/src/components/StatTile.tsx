

import './StatTile.css'

interface Props {
  label: string
  value: string
  hint?: string
  muted?: boolean 
}

export default function StatTile({ label, value, hint, muted }: Props) {
  return (
    <div className={muted ? 'stat-tile is-muted' : 'stat-tile'}>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  )
}
