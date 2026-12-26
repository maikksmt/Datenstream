import { formatAge, formatCount } from '../lib/format'

const dateTime = new Intl.DateTimeFormat('de-DE', {
  timeZone: 'Europe/Berlin',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})
const day = new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium', timeZone: 'UTC' })
const decimal = new Intl.NumberFormat('de-DE', { maximumFractionDigits: 1 })

export const NONE = 'keine Angabe'

export const at = (value: string | null | undefined) =>
  value ? `${dateTime.format(new Date(value))} Uhr` : NONE
export const date = (value: string | null | undefined) =>
  value ? day.format(new Date(value)) : NONE
export const ago = (value: string | null | undefined, now = Date.now()) =>
  value ? formatAge(now - new Date(value).getTime()) : 'nie'
export const count = (value: number | null | undefined) =>
  value === null || value === undefined ? NONE : formatCount(value)
export const number = (value: number | null | undefined, unit = '') =>
  value === null || value === undefined ? NONE : `${decimal.format(value)}${unit && ' '}${unit}`

export function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return NONE
  const units = ['Byte', 'kB', 'MB', 'GB', 'TB']
  let size = Math.abs(value)
  let index = 0
  while (size >= 1000 && index < units.length - 1) {
    size /= 1000
    index += 1
  }
  return `${value < 0 ? '−' : ''}${decimal.format(size)} ${units[index] ?? ''}`
}

export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return NONE
  const total = Math.max(0, Math.round(seconds))
  if (total < 60) return `${String(total)} s`
  const minutes = Math.floor(total / 60)
  const rest = (value: number, unit: string) => (value ? ` ${String(value)} ${unit}` : '')
  if (minutes < 60) return `${String(minutes)} min${rest(total % 60, 's')}`
  const hours = Math.floor(minutes / 60)
  if (hours < 48) return `${String(hours)} h${rest(minutes % 60, 'min')}`
  return `${String(Math.floor(hours / 24))} Tage${rest(hours % 24, 'h')}`
}

/** Wert aus einem Änderungsprotokoll in kurzer, lesbarer Form. */
export function plain(value: unknown): string {
  if (value === null || value === undefined) return 'Standard'
  if (typeof value === 'boolean') return value ? 'ja' : 'nein'
  if (Array.isArray(value)) return value.length === 0 ? 'leer' : value.map(plain).join(', ')
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value as string | number) || 'leer'
}
