/**
 * Zustand der Darstellung: loading noch nicht vollständig, stale letzte Daten ohne
 * Verbindung, broken die Karte lässt sich nicht zeichnen.
 */
export type Health = 'loading' | 'ready' | 'stale' | 'broken'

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
