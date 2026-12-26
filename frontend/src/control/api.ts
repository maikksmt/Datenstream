import type { components } from '../api/schema'

type S = components['schemas']
export type Session = S['Session']
export type Overview = S['Overview']
export type ProfileSummary = S['ProfileSummary']
export type Run = S['Run']
export type RunDetail = S['RunDetail']
export type Configuration = S['Configuration']
export type Revision = S['Revision']
export type Readiness = S['Readiness']
export type Check = S['Check']
export type Schedule = S['Schedule']
export type ScheduleList = S['ScheduleList']
export type ScheduleWrite = S['ScheduleWriteRequest']
export type Options = S['Options']
export type StationOption = S['StationOption']
export type System = S['System']
export type DataSource = S['DataSource']
export type ImportRun = S['ImportRun']
export type Retention = S['Retention']
export type RetentionRun = S['RetentionRun']
export type PolicyValues = S['PolicyValues']
export type YouTube = S['YouTube']
export type YouTubeState = S['YouTubeState']
export type Upcoming = S['Upcoming']
export type Setup = S['Setup']
export type AuditEvent = S['AuditEvent']
export type Grant = S['Grant']
export type Effect = Configuration['effects'][string]
export type RunKind = Run['kind']

const BASE = '/api/control/'
const TIMEOUT_MS = 30_000

type Fields = Record<string, unknown>

export class ControlError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: Fields

  constructor(status: number, code: string, detail: string, fields: Fields = {}) {
    super(detail)
    this.status = status
    this.code = code
    this.fields = fields
  }
}

let csrf = ''
export function setCsrf(token: string) {
  csrf = token
}

function fallbackText(status: number): string {
  if (status === 0) return 'Der Server ist nicht erreichbar. Die Aktion wurde nicht bestätigt.'
  if (status >= 500) return `Der Server meldet einen Fehler (HTTP ${String(status)}).`
  return `Die Anfrage wurde abgelehnt (HTTP ${String(status)}).`
}

export async function call<T>(
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  let response: Response
  try {
    response = await fetch(BASE + path, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
        ...(method === 'GET' ? {} : { 'X-CSRFToken': csrf }),
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ControlError(0, 'unreachable', fallbackText(0))
  }
  if (response.status === 204) return undefined as T
  const data = (await response.json().catch(() => null)) as
    (T & { code?: string; detail?: string; fields?: Fields }) | null
  if (!response.ok || data === null) {
    throw new ControlError(
      response.status,
      data?.code ?? 'error',
      data?.detail ?? fallbackText(response.status),
      data?.fields,
    )
  }
  return data
}

/** Je Absicht ein Schlüssel: Eine Wiederholung derselben Anfrage wirkt nicht doppelt. */
export function intentKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}

/** Verschachtelte Feldfehler als lesbare Zeilen, etwa „video.bitrate_kbps: …“. */
export function fieldErrors(fields: unknown, prefix = ''): { path: string; text: string }[] {
  if (Array.isArray(fields)) {
    return fields.flatMap((item: unknown) =>
      typeof item === 'string' ? [{ path: prefix, text: item }] : fieldErrors(item, prefix),
    )
  }
  if (fields && typeof fields === 'object') {
    return Object.entries(fields).flatMap(([key, value]) =>
      fieldErrors(value, prefix ? `${prefix}.${key}` : key),
    )
  }
  return typeof fields === 'string' ? [{ path: prefix, text: fields }] : []
}
