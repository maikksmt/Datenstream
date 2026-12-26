import type { Feature, Level, ReferenceState } from '../api/types'

export const REFERENCE_LABELS: Record<ReferenceState, string> = {
  low: 'unter oder gleich MNW',
  normal: 'zwischen MNW und MHW',
  high: 'über oder gleich MHW',
  unknown: 'kein Bezug zu MNW/MHW',
}

export const TIDAL_LABELS = {
  inland: null,
  tidal: 'tidebeeinflusst',
  unknown: 'Tideeinfluss ungeklärt',
} as const

export type Freshness = Level['freshness']
export type MarkerKind = ReferenceState | 'disturbed'

type Aging = Pick<Level, 'freshness' | 'fresh_until'>

/** Werte altern auch dann, wenn die API nicht mehr antwortet. */
export function freshnessAt(level: Aging, now: number): Freshness {
  if (level.freshness === 'fresh' && level.fresh_until && Date.parse(level.fresh_until) < now) {
    return 'stale'
  }
  return level.freshness
}

export function markerFor(properties: Feature['properties'], now: number) {
  const disturbed = properties.quality === 'disturbed' || properties.quality === 'unit_conflict'
  return {
    kind: (disturbed ? 'disturbed' : properties.reference_state) as MarkerKind,
    fresh: freshnessAt(properties, now) === 'fresh',
  }
}

export function qualityNote(level: Level): string | null {
  if (level.quality === 'disturbed') return level.source_comment ?? 'Störung laut Quelle'
  if (level.quality === 'unit_conflict') return 'Einheit der Quelle geändert, Import ruht'
  return null
}
