import type { Change, Level, Reference } from '../api/types'

export type Zone = 'Europe/Berlin' | 'UTC'

function formatters(timeZone: Zone) {
  const german = (options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat('de-DE', { timeZone, ...options })
  const time = { hour: '2-digit', minute: '2-digit' } as const
  return {
    time: german(time),
    clock: german({ ...time, second: '2-digit' }),
    day: german({ weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }),
    dateTime: german({ day: '2-digit', month: '2-digit', ...time }),
    isoDay: new Intl.DateTimeFormat('en-CA', { timeZone }),
  }
}

let zone: Zone = 'Europe/Berlin'
let active = formatters(zone)
const integer = new Intl.NumberFormat('de-DE')

/** Eine Seite zeigt genau eine Zeitzone; nur die Videoansicht kann sie umstellen. */
export function setZone(next: Zone) {
  if (next === zone) return
  zone = next
  active = formatters(next)
}

export const zoneNote = () => (zone === 'UTC' ? 'UTC' : 'deutsche Zeit')
export const formatTime = (value: number | string) => active.time.format(new Date(value))
export const formatClock = (value: number) => active.clock.format(new Date(value))
export const formatDay = (value: number) => active.day.format(new Date(value))
export const formatDateTime = (value: number | string) => active.dateTime.format(new Date(value))
export const formatCount = (value: number) => integer.format(value)
export const localHour = (value: number) => Number(formatTime(value).slice(0, 2))

/** „12:00 Uhr“ für heutige, sonst mit Datum, damit alte Werte nicht aktuell wirken. */
export function formatMeasuredAt(value: string, now: number): string {
  const sameDay = active.isoDay.format(new Date(value)) === active.isoDay.format(new Date(now))
  return `${sameDay ? formatTime(value) : formatDateTime(value)} ${zone === 'UTC' ? 'UTC' : 'Uhr'}`
}

export function formatAge(milliseconds: number): string {
  const minutes = Math.max(0, Math.floor(milliseconds / 60_000))
  if (minutes < 1) return 'gerade eben'
  if (minutes < 60) return `vor ${String(minutes)} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 48) return `vor ${String(hours)} h`
  return `vor ${String(Math.floor(hours / 24))} Tagen`
}

/** Dezimalzeichenkette geprüft umwandeln; fehlende Werte bleiben null, nie 0. */
export function toNumber(value: string | null | undefined): number | null {
  if (value === null || value === undefined || value.trim() === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

/** cm ohne Nachkommastellen, sofern ganzzahlig; Meterangaben mit zwei Stellen. */
export function formatNumber(value: number, unit: string): string {
  const metres = unit.startsWith('m')
  return new Intl.NumberFormat('de-DE', {
    minimumFractionDigits: metres ? 2 : 0,
    maximumFractionDigits: metres ? 2 : 1,
  }).format(value)
}

export function formatLevel(level: Pick<Level, 'value' | 'unit'>): string {
  const value = toNumber(level.value)
  return value === null ? 'kein Wert' : `${formatNumber(value, level.unit)} ${level.unit}`
}

/** Unterschiede von „m+NN“-Pegeln sind Meter, keine Höhenangabe. */
const differenceUnit = (unit: string) => (unit.startsWith('m+') ? 'm' : unit)

export function formatChange(change: Change | null): string {
  const value = toNumber(change?.difference)
  if (!change || value === null) return 'keine Vergleichsmessung'
  const sign = value > 0 ? '+' : value < 0 ? '−' : '±'
  return `${sign}${formatNumber(Math.abs(value), change.unit)} ${differenceUnit(change.unit)}`
}

export function formatReference(reference: Reference): string {
  const value = toNumber(reference.value)
  return value === null ? '' : `${reference.code} ${formatNumber(value, reference.unit)}`
}
