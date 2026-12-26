import { useCallback, useEffect, useState } from 'react'
import { PUBLIC_SOURCE, type SnapshotSource } from '../../api/client'
import type { Snapshot } from '../../api/types'
import { useRotation, useSelection } from '../../hooks/useFocus'
import { useNow } from '../../hooks/useNow'
import { usePolling } from '../../hooks/usePolling'
import { StreamStage } from '../../layouts/StreamStage'
import { formatLevel, formatMeasuredAt, formatTime } from '../../lib/format'
import { type Bounds, GERMANY, GermanyMap, type Hover, type MapState } from '../../maps/GermanyMap'
import { useRegions } from '../../maps/regions'
import type { Health } from '../../stage/types'
import { Controls } from './Controls'
import { FocusPanel } from './FocusPanel'
import { Footer } from './Footer'
import { Header, OFFLINE_AFTER, noticeFor } from './Header'
import { Kpis } from './Kpis'
import { Legend } from './Legend'
import { Rankings } from './Rankings'

export interface BoardOptions {
  source: SnapshotSource
  /** Ändert sich mit den Moduleinstellungen und löst einen neuen Abruf aus. */
  revision: string
  title: string
  subtitle: string
  note: string
  bounds: Bounds
  mapRight: boolean
  kpis: boolean
  rankings: boolean
  tidalRanking: boolean
  focus: boolean
  legend: boolean
  paused: boolean
}

const PUBLIC: BoardOptions = {
  source: PUBLIC_SOURCE,
  revision: '',
  title: 'Pegelmonitor',
  subtitle: 'Wasserstände an Bundeswasserstraßen',
  note: '',
  bounds: GERMANY,
  mapRight: false,
  kpis: true,
  rankings: true,
  tidalRanking: false,
  focus: true,
  legend: true,
  paused: false,
}

export default function PegelDashboard({ stream }: { stream: boolean }) {
  if (!stream) return <Board stream={false} pixelRatio={window.devicePixelRatio} />
  return (
    <StreamStage>
      {(scale) => <Board stream pixelRatio={Math.max(1, window.devicePixelRatio * scale)} />}
    </StreamStage>
  )
}

const NO_ENTRIES: Snapshot['dashboard']['focus'] = []

interface BoardProps {
  stream: boolean
  pixelRatio: number
  options?: BoardOptions
  onHealth?: (health: Health) => void
}

export function Board({ stream, pixelRatio, options = PUBLIC, onHealth }: BoardProps) {
  const { snapshot, clock, failures, receivedAt } = usePolling(options.source, options.revision)
  const now = useNow(clock)
  const minute = Math.floor(now / 60_000) * 60_000
  const dashboard = snapshot?.dashboard ?? null
  const notice = noticeFor(dashboard, failures, receivedAt)
  const asOf =
    dashboard && failures >= OFFLINE_AFTER
      ? `Stand ${formatTime(dashboard.generated_at)} Uhr`
      : null

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [paused, setPaused] = useState(false)
  const [region, setRegion] = useState('')
  const [hover, setHover] = useState<Hover | null>(null)
  const regions = useRegions(!stream)
  const bounds = regions.find((item) => item.name === region)?.bounds ?? options.bounds

  const rotating = useRotation(
    dashboard?.focus ?? NO_ENTRIES,
    dashboard?.focus_seconds ?? 30,
    paused || options.paused || selectedId !== null,
  )
  const selection = useSelection(selectedId, dashboard?.snapshot_id)
  const entry = selection ? selection.entry : rotating
  const position: [number, number] | null =
    entry && entry.station.longitude !== null && entry.station.latitude !== null
      ? [entry.station.longitude, entry.station.latitude]
      : null
  const select = useCallback((id: string | null) => {
    setSelectedId(id)
  }, [])
  const hovered = hover && snapshot?.map.features.find((feature) => feature.id === hover.id)

  const [mapState, setMapState] = useState<MapState>('loading')
  const health: Health =
    mapState === 'failed'
      ? 'broken'
      : !snapshot || mapState === 'loading'
        ? 'loading'
        : failures >= OFFLINE_AFTER
          ? 'stale'
          : 'ready'
  useEffect(() => {
    onHealth?.(health)
  }, [health, onHealth])
  const side = options.kpis || options.rankings || options.focus

  return (
    <div
      className={[
        'board',
        stream ? 'stream' : 'operate',
        options.mapRight && 'map-right',
        !side && 'map-only',
      ]
        .filter(Boolean)
        .join(' ')}
      data-state={dashboard?.system_state ?? 'loading'}
    >
      <Header
        title={options.title}
        subtitle={options.subtitle}
        now={now}
        demo={dashboard?.data_mode === 'demo'}
        notice={notice}
      />
      {notice.text && <p className={`banner ${notice.tone}`}>{notice.text}</p>}
      {!stream && snapshot && (
        <Controls
          map={snapshot.map}
          regions={regions}
          region={region}
          onRegion={setRegion}
          selected={selectedId}
          onSelect={select}
          paused={paused}
          onPaused={setPaused}
        />
      )}
      <main className="content">
        <section className="panel map" aria-label="Karte">
          <div className="map-area">
            <GermanyMap
              data={snapshot?.map ?? null}
              minute={minute}
              focus={position}
              bounds={bounds}
              interactive={!stream}
              paddingLeft={stream && options.legend ? 350 : 24}
              pixelRatio={pixelRatio}
              onSelect={select}
              onHover={setHover}
              onState={setMapState}
            />
            {hover && hovered && (
              <div className="tooltip" style={{ left: hover.x, top: hover.y }}>
                <b>{formatLevel(hovered.properties)}</b>
                <span>{hovered.properties.name}</span>
                <small>
                  {hovered.properties.measured_at
                    ? formatMeasuredAt(hovered.properties.measured_at, now)
                    : 'noch keine Messung'}
                </small>
              </div>
            )}
          </div>
          {options.legend && dashboard && dashboard.counts.total > 0 && (
            <Legend dashboard={dashboard} asOf={asOf} />
          )}
        </section>
        <div className="side">
          {dashboard && dashboard.counts.total > 0 ? (
            <>
              {options.kpis && <Kpis dashboard={dashboard} asOf={asOf} />}
              {options.rankings && (
                <Rankings
                  dashboard={dashboard}
                  showTidal={!stream || options.tidalRanking}
                  asOf={asOf}
                  {...(!stream && { onSelect: select })}
                />
              )}
              {options.focus && entry && (
                <FocusPanel
                  key={entry.station.id}
                  entry={entry}
                  now={now}
                  revision={dashboard.snapshot_id}
                  historyComplete={dashboard.history.complete}
                  fontSize={stream ? 18 : 13}
                  pixelRatio={pixelRatio}
                  showTable={!stream}
                />
              )}
              {options.focus && !entry && (
                <section className="panel focus">
                  <p className="empty">
                    {selection && !selection.failed
                      ? 'Station wird geladen.'
                      : selection
                        ? 'Diese Station ist derzeit nicht abrufbar.'
                        : 'Derzeit hat keine Fokusstation einen Messwert.'}
                  </p>
                </section>
              )}
            </>
          ) : (
            <section className="panel waiting">
              <h2>{notice.short}</h2>
              <p>{notice.text ?? 'Der Katalog enthält keine Station mit Wasserstand.'}</p>
            </section>
          )}
        </div>
      </main>
      <Footer dashboard={dashboard} now={now} note={options.note} />
    </div>
  )
}
