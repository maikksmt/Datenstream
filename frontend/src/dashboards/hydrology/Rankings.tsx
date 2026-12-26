import type { Dashboard, RankingEntry } from '../../api/types'
import { formatChange, formatCount, formatLevel } from '../../lib/format'

interface ListProps {
  title: string
  symbol: string
  note: string
  entries: readonly RankingEntry[]
  empty: string
  onSelect?: ((id: string) => void) | undefined
}

function Ranking({ title, symbol, note, entries, empty, onSelect }: ListProps) {
  return (
    <section className="panel ranking">
      <h2>
        <span aria-hidden>{symbol}</span> {title}
      </h2>
      <p className="note">{note}</p>
      {entries.length === 0 ? (
        <p className="empty">{empty}</p>
      ) : (
        <ol>
          {entries.map(({ station, level, change }) => (
            <li key={station.id}>
              <span className="who">
                {onSelect ? (
                  <button
                    type="button"
                    onClick={() => {
                      onSelect(station.id)
                    }}
                  >
                    {station.name}
                  </button>
                ) : (
                  <b>{station.name}</b>
                )}
                <small>
                  {station.water ?? 'Gewässer unbekannt'}
                  {station.tidal === 'unknown' && ' · Tide ungeklärt'}
                </small>
              </span>
              <span className="what">
                <b>{formatChange(change)}</b>
                <small>auf {formatLevel(level)}</small>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

interface Props {
  dashboard: Dashboard
  showTidal: boolean
  asOf: string | null
  onSelect?: (id: string) => void
}

export function Rankings({ dashboard, showTidal, asOf, onSelect }: Props) {
  const { rankings, trend_counts: trend, history } = dashboard
  const empty = history.complete
    ? 'Derzeit keine vergleichbaren Messungen.'
    : 'Historie wird aufgebaut.'
  const select = onSelect
  return (
    <div className="rankings">
      <Ranking
        title="Stärkster Anstieg in 24 h"
        symbol="▲"
        note={asOf ?? `${formatCount(trend.rising)} Pegel ohne Tide gestiegen`}
        entries={rankings.rising}
        empty={empty}
        onSelect={select}
      />
      <Ranking
        title="Stärkster Rückgang in 24 h"
        symbol="▼"
        note={asOf ?? `${formatCount(trend.falling)} Pegel ohne Tide gefallen`}
        entries={rankings.falling}
        empty={empty}
        onSelect={select}
      />
      {showTidal && (
        <Ranking
          title="Mit oder ungeklärter Tide: Differenz"
          symbol="≈"
          note={asOf ?? 'zu gestern, abhängig von der Tidephase, kein Trend'}
          entries={rankings.tidal}
          empty={empty}
          onSelect={select}
        />
      )}
    </div>
  )
}
