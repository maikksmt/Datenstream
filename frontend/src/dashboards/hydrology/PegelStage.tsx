import { useMemo } from 'react'
import { type Bounds, GERMANY } from '../../maps/GermanyMap'
import type { StageModuleProps } from '../../stage/types'
import { Board, type BoardOptions } from './PegelDashboard'

function bounds(value: unknown): Bounds {
  const valid =
    Array.isArray(value) && value.length === 4 && value.every((item) => Number.isFinite(item))
  return valid ? (value as Bounds) : GERMANY
}

/** Pegelanzeige eines Streamprofils; dieselbe Darstellung wie in der öffentlichen Ansicht. */
export default function PegelStage({ base, state, pixelRatio, onHealth }: StageModuleProps) {
  const { display, module } = state
  const source = useMemo(
    () => ({ dashboard: `${base}dashboard/`, features: `${base}features/` }),
    [base],
  )
  const options: BoardOptions = {
    source,
    revision: JSON.stringify(module),
    title: display.title,
    subtitle: display.subtitle,
    note: display.source_note,
    bounds: bounds(module['bounds']),
    mapRight: display.layout === 'map_right',
    kpis: display.show_kpis,
    rankings: display.show_rankings,
    tidalRanking: module['show_tidal_ranking'] === true,
    focus: display.show_focus,
    legend: display.show_legend,
    paused: state.rotation_paused,
  }
  return <Board stream pixelRatio={pixelRatio} options={options} onHealth={onHealth} />
}
