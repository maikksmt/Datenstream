import type { MeasurementPage, Reference } from '../api/types'
import { berlinHour, toNumber } from '../lib/format'

export type Point = [number, number | null]
const HOUR = 3_600_000

/** Fügt an Messlücken null ein, damit die Kurve dort unterbrochen wird. */
export function toPoints(page: MeasurementPage): Point[] {
  const intervalMinutes = page.equidistance_minutes ?? 60
  const maximumGap = Math.max(intervalMinutes * 2.5, 10) * 60_000
  const points: Point[] = []
  let previous: number | null = null
  for (const item of page.results) {
    const at = Date.parse(item.measured_at)
    const value = toNumber(item.value)
    if (previous !== null && at - previous > maximumGap) points.push([previous + 1, null])
    points.push([at, value])
    previous = at
  }
  return points
}

/** Beschriftung zu vollen Berliner Stunden, die durch den Schritt teilbar sind. */
export function hourTicks(start: number, end: number, step = 4): number[] {
  const ticks: number[] = []
  for (let at = Math.ceil(start / HOUR) * HOUR; at <= end; at += HOUR) {
    if (berlinHour(at) % step === 0) ticks.push(at)
  }
  return ticks
}

export function valueRange(points: readonly Point[]): [number, number] | null {
  const values = points.flatMap(([, value]) => (value === null ? [] : [value]))
  if (values.length === 0) return null
  return [Math.min(...values), Math.max(...values)]
}

/** Achse mit Mindestspanne, damit Millimeterrauschen nicht dramatisch aussieht. */
export function axisBounds([low, high]: [number, number], unit: string): [number, number] {
  const metres = unit.startsWith('m')
  const minimum = metres ? 0.2 : 20
  const span = Math.max(high - low, minimum)
  const middle = (low + high) / 2
  const step = metres ? 0.05 : 5
  const lower = Math.floor((middle - span * 0.65) / step) * step
  const upper = Math.ceil((middle + span * 0.65) / step) * step
  return [Number(lower.toFixed(2)), Number(upper.toFixed(2))]
}

/** Nur Kennwerte innerhalb der sichtbaren Achse werden als Linie gezeichnet. */
export function visibleReferences(references: readonly Reference[], bounds: [number, number]) {
  return references.flatMap((reference) => {
    const value = toNumber(reference.value)
    return value !== null && value > bounds[0] && value < bounds[1]
      ? [{ code: reference.code, value }]
      : []
  })
}
