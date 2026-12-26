import type { Dashboard } from '../../api/types'
import { formatCount, formatTime } from '../../lib/format'

interface Props {
  dashboard: Dashboard
  /** Ohne Verbindung: Stand der Zahlen, damit sie nicht als aktuell gelten. */
  asOf: string | null
}

export function Kpis({ dashboard, asOf }: Props) {
  const { counts } = dashboard
  const share = counts.total > 0 ? Math.round((counts.fresh / counts.total) * 100) : 0
  const tiles = [
    {
      label: 'Pegel gesamt',
      value: counts.total,
      note: `${formatCount(counts.on_map)} auf der Karte`,
    },
    { label: 'aktuell', value: counts.fresh, note: `${String(share)} % aller Pegel` },
    { label: 'veraltet', value: counts.stale, note: `${formatCount(counts.unknown)} ohne Wert` },
    { label: 'gestört', value: counts.disturbed, note: 'laut Quelle' },
  ]
  return (
    <section
      className="kpis"
      aria-label={`Kennzahlen, Stand ${formatTime(dashboard.generated_at)} Uhr`}
    >
      {tiles.map((tile) => (
        <div className="panel kpi" key={tile.label}>
          <strong className={asOf ? 'aged' : ''}>{formatCount(tile.value)}</strong>
          <span>{tile.label}</span>
          <small className={asOf ? 'warn-text' : ''}>{asOf ?? tile.note}</small>
        </div>
      ))}
    </section>
  )
}
