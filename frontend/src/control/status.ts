import type { ProfileSummary, Run } from './api'
import type { Tone } from './ui'

const TONES: Record<ProfileSummary['status'], Tone> = {
  configured: 'idle',
  ready: 'ok',
  queued: 'warn',
  preparing: 'warn',
  starting: 'warn',
  local_test: 'active',
  encoding: 'active',
  preview: 'active',
  paused: 'warn',
  unconfirmed: 'warn',
  live: 'active',
  stopping: 'warn',
  failed: 'bad',
  authorization_required: 'bad',
  disabled: 'idle',
}
export const profileTone = (status: ProfileSummary['status']): Tone => TONES[status]

export function runTone(run: Run): Tone {
  if (run.active) return run.state === 'running' ? 'active' : 'warn'
  if (run.state === 'failed' || run.state === 'interrupted' || run.error) return 'bad'
  // Lokal beendet heißt noch nicht, dass auch die Sendung auf YouTube beendet ist.
  if (run.youtube?.external === 'unknown') return 'bad'
  if (run.youtube?.external === 'open' || run.youtube?.external === 'pending') return 'warn'
  return run.probe && run.probe.ok === false ? 'warn' : 'ok'
}

export const KIND: Record<Run['kind'], string> = {
  local_test: 'Lokaler Test',
  broadcast: 'YouTube-Sendung',
}
export const PRIVACY: Record<string, string> = {
  private: 'privat',
  unlisted: 'nicht gelistet',
  public: 'öffentlich',
}
export const TRIGGER: Record<string, string> = {
  manual: 'von Hand',
  schedule: 'Zeitplan',
  replacement: 'Ersatzübertragung',
}
export const LIFE_CYCLE: Record<string, string> = {
  created: 'angelegt, unvollständig',
  ready: 'bereit',
  testStarting: 'Vorschau startet',
  testing: 'Vorschau',
  liveStarting: 'geht live',
  live: 'live',
  complete: 'beendet',
  revoked: 'von YouTube entfernt',
}
export const EXTERNAL: Record<string, string> = {
  pending: 'noch nicht angelegt',
  open: 'auf YouTube vorhanden',
  closed: 'auf YouTube beendet',
  unused: 'angelegt, nie gesendet',
  unknown: 'Zustand auf YouTube ungeklärt',
}
