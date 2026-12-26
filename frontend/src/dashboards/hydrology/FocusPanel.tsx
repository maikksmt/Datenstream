import type { FocusEntry } from '../../api/types'
import { LevelChart } from '../../charts/LevelChart'
import { toPoints, valueRange } from '../../charts/series'
import { Marker } from '../../components/Marker'
import { useMeasurements } from '../../hooks/useMeasurements'
import {
  formatAge,
  formatChange,
  formatDateTime,
  formatLevel,
  formatMeasuredAt,
  formatNumber,
  formatReference,
  toNumber,
  zoneNote,
} from '../../lib/format'
import { REFERENCE_LABELS, TIDAL_LABELS, freshnessAt, qualityNote } from '../../lib/states'

interface Props {
  entry: FocusEntry
  now: number
  revision: string
  historyComplete: boolean
  fontSize: number
  pixelRatio: number
  showTable: boolean
}

export function FocusPanel(props: Props) {
  const { entry, now, revision, historyComplete, fontSize, pixelRatio, showTable } = props
  const { station, level, change, references } = entry
  const { page, failed } = useMeasurements(level.time_series_id, revision)
  const freshness = freshnessAt(level, now)
  const fresh = freshness === 'fresh'
  const note = qualityNote(level)
  const range = page ? valueRange(toPoints(page)) : null
  const place = [
    station.water,
    station.river_km && `km ${formatNumber(Number(station.river_km), 'km')}`,
    TIDAL_LABELS[station.tidal],
  ].filter(Boolean)

  return (
    <section className="panel focus" aria-label={`Fokusstation ${station.name}`}>
      <div className="focus-head">
        <div>
          <p className="eyebrow">Fokusstation</p>
          <h2>{station.name}</h2>
          <p className="note">{place.join(' · ')}</p>
        </div>
        <div className="focus-value">
          <strong className={fresh ? '' : 'aged'}>{formatLevel(level)}</strong>
          <span>
            {level.measured_at
              ? `gemessen ${formatMeasuredAt(level.measured_at, now)}, ${formatAge(now - Date.parse(level.measured_at))}`
              : 'noch keine Messung'}
          </span>
        </div>
      </div>
      <ul className="facts">
        <li>
          24 h: <b>{formatChange(change)}</b>
        </li>
        <li>
          <Marker kind={note ? 'disturbed' : level.reference_state} fresh={fresh} />
          <span>{note ?? REFERENCE_LABELS[level.reference_state]}</span>
        </li>
        {freshness === 'stale' && <li className="warn-text">! Wert ist veraltet</li>}
        {references.length > 0 && (
          <li>
            Kennwerte: {references.map(formatReference).join(' · ')} {level.unit}
          </li>
        )}
      </ul>
      <div className="chart-area">
        {page && range ? (
          <LevelChart
            page={page}
            references={references}
            fontSize={fontSize}
            pixelRatio={pixelRatio}
            label={`Verlauf der letzten 24 Stunden: ${formatNumber(range[0], page.unit)} bis ${formatNumber(range[1], page.unit)} ${page.unit}`}
          />
        ) : (
          <p className="empty">
            {failed
              ? 'Der Verlauf ist derzeit nicht abrufbar.'
              : !page
                ? 'Verlauf wird geladen.'
                : historyComplete
                  ? 'In den letzten 24 Stunden liegen keine Messwerte vor.'
                  : 'Historie wird aufgebaut.'}
          </p>
        )}
      </div>
      <p className="note chart-caption">
        Letzte 24 h in {level.unit}, {zoneNote()}. Unterbrechungen sind Messlücken.
        {failed && page && ' Verlauf derzeit nicht aktualisierbar.'}
      </p>
      {showTable && page && range && (
        <details>
          <summary>Verlauf als Tabelle</summary>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label="Messwerte der letzten 24 Stunden"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Zeit</th>
                  <th scope="col">Wert ({page.unit})</th>
                </tr>
              </thead>
              <tbody>
                {page.results.map((item) => {
                  const value = toNumber(item.value)
                  return (
                    <tr key={item.measured_at}>
                      <td>{formatDateTime(item.measured_at)}</td>
                      <td>{value === null ? 'kein Wert' : formatNumber(value, page.unit)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  )
}
