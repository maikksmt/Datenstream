import type { FeatureCollection } from '../../api/types'
import type { Region } from '../../maps/regions'

interface Props {
  map: FeatureCollection
  regions: readonly Region[]
  region: string
  onRegion: (name: string) => void
  selected: string | null
  onSelect: (id: string | null) => void
  paused: boolean
  onPaused: (paused: boolean) => void
}

const label = (name: string, water: string | null) => (water ? `${name} (${water})` : name)

export function Controls(props: Props) {
  const { map, regions, region, onRegion, selected, onSelect, paused, onPaused } = props
  const stations = map.features
    .map(({ id, properties }) => ({ id, label: label(properties.name, properties.water) }))
    .sort((a, b) => a.label.localeCompare(b.label, 'de'))
  return (
    <div className="controls">
      <label>
        Kartenausschnitt
        <select
          value={region}
          onChange={(event) => {
            onRegion(event.target.value)
          }}
        >
          <option value="">Deutschland</option>
          {regions.map((item) => (
            <option key={item.name}>{item.name}</option>
          ))}
        </select>
      </label>
      <label>
        Station
        <select
          value={selected ?? ''}
          onChange={(event) => {
            onSelect(event.target.value || null)
          }}
        >
          <option value="">Automatischer Wechsel</option>
          {stations.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        aria-pressed={paused}
        disabled={selected !== null}
        onClick={() => {
          onPaused(!paused)
        }}
      >
        {paused ? 'Wechsel fortsetzen' : 'Wechsel anhalten'}
      </button>
      <a href="/dashboards/pegel/?mode=stream">Streamansicht</a>
      <a href="/">Alle Dashboards</a>
    </div>
  )
}
