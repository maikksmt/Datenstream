/** Zustand der Darstellung: loading noch nie Daten, stale letzte Daten ohne Verbindung. */
export type Health = 'loading' | 'ready' | 'stale'

export interface StageState {
  component: string
  display: {
    title: string
    subtitle: string
    source_note: string
    timezone: 'Europe/Berlin' | 'UTC'
    layout: 'map_left' | 'map_right'
    show_kpis: boolean
    show_rankings: boolean
    show_focus: boolean
    show_legend: boolean
  }
  module: Record<string, unknown>
  maintenance: { active: boolean; title: string; text: string }
  rotation_paused: boolean
  video: { resolution: string }
  is_test_module: boolean
}

export interface StageModuleProps {
  /** Basisadresse der Anzeigedaten mit abschließendem Schrägstrich */
  base: string
  state: StageState
  pixelRatio: number
  onHealth: (health: Health) => void
}
