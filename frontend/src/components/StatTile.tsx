// Indicateur chiffré des tableaux de bord et de l'accueil (SC-61, SC-62) : libellé, valeur, précision.
// À part des graphiques : il ne charge pas Recharts.

import './StatTile.css'

interface Props {
  label: string
  value: string
  hint?: string
  muted?: boolean // valeur indisponible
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
