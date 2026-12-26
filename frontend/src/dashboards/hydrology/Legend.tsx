import type { Dashboard } from '../../api/types'
import { Marker } from '../../components/Marker'
import { formatCount } from '../../lib/format'
import { REFERENCE_LABELS } from '../../lib/states'

const ORDER = ['high', 'normal', 'low', 'unknown'] as const

/** Legende mit Anzahlen; Zahlen betreffen nur frische Messwerte. */
export function Legend({ dashboard, asOf }: { dashboard: Dashboard; asOf: string | null }) {
  return (
    <aside className="legend" aria-label="Legende">
      <h2>Lage zu langjährigen Kennwerten</h2>
      {asOf && <p className="warn-text">Anzahlen: {asOf}</p>}
      <ul>
        {ORDER.map((kind) => (
          <li key={kind}>
            <Marker kind={kind} />
            <span>{REFERENCE_LABELS[kind]}</span>
            <b>{formatCount(dashboard.reference_counts[kind])}</b>
          </li>
        ))}
      </ul>
      <ul>
        <li>
          <Marker kind="normal" fresh={false} />
          <span>nur Kontur: Wert veraltet</span>
        </li>
        <li>
          <Marker kind="disturbed" />
          <span>Störungshinweis der Quelle</span>
        </li>
      </ul>
      <p>
        MNW/MHW: mittleres Niedrig- bzw. Hochwasser.
        <br />
        Kennwerte sind keine Warnstufen.
      </p>
    </aside>
  )
}
