import { describe, expect, it } from 'vitest'
import type { Dashboard, Feature, FocusEntry, MeasurementPage, Reference } from '../src/api/types'
import {
  axisBounds,
  hourTicks,
  toPoints,
  valueRange,
  visibleReferences,
} from '../src/charts/series'
import { noticeFor } from '../src/dashboards/hydrology/Header'
import { rotationList } from '../src/hooks/useFocus'
import { nextDelay } from '../src/hooks/usePolling'
import { stageScale } from '../src/layouts/StreamStage'
import {
  formatAge,
  formatChange,
  formatLevel,
  formatMeasuredAt,
  formatTime,
  toNumber,
} from '../src/lib/format'
import { freshnessAt, markerFor } from '../src/lib/states'
import { toRegions } from '../src/maps/regions'

const at = (value: string) => Date.parse(value)

describe('Zahlen und Einheiten', () => {
  it('macht aus fehlenden Werten nie eine Null', () => {
    expect(toNumber(null)).toBeNull()
    expect(toNumber('')).toBeNull()
    expect(toNumber('abc')).toBeNull()
    expect(toNumber('0')).toBe(0)
    expect(formatLevel({ value: null, unit: 'cm' })).toBe('kein Wert')
    expect(formatLevel({ value: '0.0000', unit: 'cm' })).toBe('0 cm')
  })

  it('formatiert deutsch und behält die Einheit der Quelle', () => {
    expect(formatLevel({ value: '-12.5000', unit: 'cm' })).toBe('-12,5 cm')
    expect(formatLevel({ value: '113.4500', unit: 'm+NN' })).toBe('113,45 m+NN')
  })

  it('zeigt Änderungen mit Vorzeichen, Höhendifferenzen in Metern', () => {
    const change = (difference: string | null, unit = 'cm') =>
      formatChange({ difference, unit } as NonNullable<Parameters<typeof formatChange>[0]>)
    expect(change('12')).toBe('+12 cm')
    expect(change('-3')).toBe('−3 cm')
    expect(change('0')).toBe('±0 cm')
    expect(change('0.05', 'm+NN')).toBe('+0,05 m')
    expect(change(null)).toBe('keine Vergleichsmessung')
    expect(formatChange(null)).toBe('keine Vergleichsmessung')
  })
})

describe('Zeit in Europe/Berlin', () => {
  it('beachtet Sommer- und Winterzeit', () => {
    expect(formatTime('2026-01-15T12:00:00Z')).toBe('13:00')
    expect(formatTime('2026-07-15T12:00:00Z')).toBe('14:00')
  })

  it('nennt das Datum, sobald ein Wert nicht von heute ist', () => {
    const now = at('2026-01-15T12:00:00Z')
    expect(formatMeasuredAt('2026-01-15T11:45:00Z', now)).toBe('12:45 Uhr')
    // 23:30 UTC ist in Berlin bereits der 15. Januar.
    expect(formatMeasuredAt('2026-01-14T23:30:00Z', now)).toBe('00:30 Uhr')
    expect(formatMeasuredAt('2026-01-14T11:45:00Z', now)).toMatch(/14\.01\..*12:45 Uhr/)
  })

  it('beschreibt das Alter', () => {
    expect(formatAge(-5000)).toBe('gerade eben')
    expect(formatAge(5 * 60_000)).toBe('vor 5 min')
    expect(formatAge(3 * 3_600_000)).toBe('vor 3 h')
    expect(formatAge(72 * 3_600_000)).toBe('vor 3 Tagen')
  })
})

describe('Aktualität und Marker', () => {
  const level = { freshness: 'fresh', fresh_until: '2026-01-15T12:30:00Z' } as const

  it('lässt Werte ohne neue Antwort altern', () => {
    expect(freshnessAt(level, at('2026-01-15T12:29:00Z'))).toBe('fresh')
    expect(freshnessAt(level, at('2026-01-15T12:31:00Z'))).toBe('stale')
  })

  it('zeigt Störungen vor der Kennwertlage', () => {
    const properties = { ...level, quality: 'disturbed', reference_state: 'high' }
    const marker = markerFor(properties as Feature['properties'], at('2026-01-15T12:00:00Z'))
    expect(marker).toEqual({ kind: 'disturbed', fresh: true })
  })
})

describe('Verlauf', () => {
  const page = (results: [string, string | null][], equidistance_minutes: number | null = 15) =>
    ({
      equidistance_minutes,
      results: results.map(([measured_at, value]) => ({ measured_at, value })),
    }) as MeasurementPage

  it('unterbricht die Kurve an Lücken, aber nicht bei leichtem Versatz', () => {
    const points = toPoints(
      page([
        ['2026-01-15T10:00:00Z', '100'],
        ['2026-01-15T10:30:00Z', '101'],
        ['2026-01-15T12:00:00Z', '102'],
      ]),
    )
    expect(points.map(([, value]) => value)).toEqual([100, 101, null, 102])
  })

  it('zeichnet fehlende Werte nicht als 0', () => {
    const points = toPoints(page([['2026-01-15T10:00:00Z', null]]))
    expect(points[0]?.[1]).toBeNull()
    expect(valueRange(points)).toBeNull()
  })

  it('beschriftet auch am Tag der Zeitumstellung volle Berliner Stunden', () => {
    const labels = (start: string, end: string) => hourTicks(at(start), at(end)).map(formatTime)
    expect(labels('2026-03-28T20:00:00Z', '2026-03-29T12:00:00Z')).toEqual([
      '00:00',
      '04:00',
      '08:00',
      '12:00',
    ])
    expect(labels('2026-10-24T20:00:00Z', '2026-10-25T12:00:00Z')).toEqual([
      '00:00',
      '04:00',
      '08:00',
      '12:00',
    ])
  })

  it('hält eine Mindestspanne ein und zeigt nur sichtbare Kennwerte', () => {
    const [low, high] = axisBounds([200, 201], 'cm')
    expect(high - low).toBeGreaterThanOrEqual(20)
    const references = [
      { code: 'MW', name: '', value: '205', unit: 'cm', validity: {} },
      { code: 'MHW', name: '', value: '900', unit: 'cm', validity: {} },
    ] as Reference[]
    expect(visibleReferences(references, [low, high]).map((item) => item.code)).toEqual(['MW'])
  })
})

describe('Ablauf', () => {
  it('fragt regulär im festen Takt und bei Fehlern mit begrenztem Abstand', () => {
    expect(nextDelay(30, 0)).toBe(30_000)
    expect(nextDelay(30, 1, 0.5)).toBe(5000)
    expect(nextDelay(30, 3, 0.5)).toBe(20_000)
    expect(nextDelay(30, 50, 1)).toBeLessThanOrEqual(375_000)
  })

  it('bevorzugt geeignete Stationen und überspringt solche ohne Wert', () => {
    const entry = (name: string, suitable: boolean, value: string | null) =>
      ({ station: { name }, suitable, level: { value } }) as FocusEntry
    const names = (list: FocusEntry[]) => rotationList(list).map((item) => item.station.name)
    expect(names([entry('a', true, '1'), entry('b', false, '2')])).toEqual(['a'])
    expect(names([entry('b', false, '2'), entry('c', false, null)])).toEqual(['b'])
  })

  it('skaliert die Bühne ohne Verzerrung', () => {
    expect(stageScale(1920, 1080)).toBe(1)
    expect(stageScale(2560, 1440)).toBeCloseTo(4 / 3)
    expect(stageScale(1920, 540)).toBe(0.5)
  })

  it('ermittelt Länderausschnitte aus der Geometrie', () => {
    const regions = toRegions({
      type: 'FeatureCollection',
      features: [
        {
          type: 'Feature',
          properties: { name: 'Beispiel' },
          geometry: {
            type: 'MultiPolygon',
            coordinates: [
              [
                [
                  [7, 50],
                  [8, 51],
                  [7, 51],
                  [7, 50],
                ],
              ],
              [
                [
                  [9, 49],
                  [9.5, 49.5],
                  [9, 49],
                ],
              ],
            ],
          },
        },
      ],
    })
    expect(regions).toEqual([{ name: 'Beispiel', bounds: [7, 49, 9.5, 51] }])
  })
})

describe('Statusmeldung', () => {
  const dashboard = (system_state: string) =>
    ({ system_state, history: { ready: 3, expected: 10, complete: false } }) as Dashboard

  it('unterscheidet Laden, fehlende Verbindung und Offlinebetrieb', () => {
    expect(noticeFor(null, 0, null).short).toBe('Verbinde')
    expect(noticeFor(null, 1, null).short).toBe('Keine Verbindung')
    expect(noticeFor(dashboard('ok'), 1, 0).short).toBe('Abruf läuft')
    const offline = noticeFor(dashboard('ok'), 2, at('2026-01-15T12:00:00Z'))
    expect(offline.text).toContain('13:00 Uhr')
  })

  it('übersetzt jeden Systemzustand', () => {
    expect(noticeFor(dashboard('initial'), 0, 0).short).toBe('Erster Import')
    expect(noticeFor(dashboard('building'), 0, 0).text).toContain('3 von 10')
    expect(noticeFor(dashboard('degraded'), 0, 0).tone).toBe('warn')
  })
})
