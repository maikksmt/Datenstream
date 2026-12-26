import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { withValue, withoutValue } from '../src/control/configFields'
import ControlCenter from '../src/control/ControlCenter'
import { fieldErrors, intentKey } from '../src/control/api'
import type { Run } from '../src/control/api'
import { bytes, duration, plain } from '../src/control/format'
import { guardLeaving, navigate } from '../src/control/router'
import { runTone } from '../src/control/status'

type Answer = [status: number, body: unknown]
let answers: Record<string, Answer | (() => Answer)>
let sent: { method: string; path: string; body: unknown; csrf: string | null }[]

const session = (permissions: string[] | null) => ({
  csrf_token: 'marke',
  csrf_header: 'X-CSRFToken',
  data_mode: 'live',
  version: '0.2.0',
  user: permissions && { username: 'maria', role: 'Administrator', is_staff: false, permissions },
  confirmed_until: null,
})

beforeEach(() => {
  sent = []
  answers = {}
  // jsdom kennt keine modalen Dialoge.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
  }
  vi.stubGlobal('fetch', (path: string, init: RequestInit) => {
    const method = init.method ?? 'GET'
    const short = path.replace('/api/control/', '')
    const body = typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    sent.push({ method, path: short, body, csrf: new Headers(init.headers).get('X-CSRFToken') })
    const found = answers[`${method} ${short}`] ?? [404, { code: 'not_found', detail: short }]
    const [status, content] = typeof found === 'function' ? found() : found
    return Promise.resolve(
      new Response(status === 204 ? null : JSON.stringify(content), { status }),
    )
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const youtube = (writes: boolean) => ({
  test_provider: false,
  configured: true,
  missing_settings: [],
  redirect_uri: 'https://x/',
  scope: '',
  quota: {
    used: 0,
    limit: 10000,
    exhausted: false,
    statistics_available: true,
    polling_available: true,
    control_available: true,
  },
  connections: [
    {
      id: 1,
      channel_title: 'Kanal A',
      channel_id: 'UC1',
      status: 'connected',
      status_detail: '',
      writes_enabled: writes,
      public_enabled: false,
      live_access: 'not_enabled',
      live_detail: 'Noch nicht freigeschaltet, bis zu 24 Stunden.',
      live_checked_at: null,
      connected_at: '2026-12-26T12:00:00Z',
      verified_at: '2026-12-26T12:00:00Z',
    },
  ],
})

function openYouTube(permissions: string[]) {
  window.history.replaceState(null, '', '/control/youtube/')
  answers['GET session/'] = [200, session(permissions)]
  answers['GET youtube/'] = [200, youtube(false)]
  render(<ControlCenter />)
}

/** Der Knopf im Rückfragedialog trägt dieselbe Aufschrift und steht dahinter. */
const lastButton = () => {
  const button = screen.getAllByRole('button', { name: 'Sendesperre aufheben' }).at(-1)
  if (!button) throw new Error('Knopf fehlt')
  return button
}

test('eine geschützte Aktion fragt das Passwort ab und läuft danach genau einmal', async () => {
  openYouTube(['youtube.manage_youtube'])
  let confirmed = false
  answers['POST youtube/connections/1/writes/'] = () =>
    confirmed
      ? [200, youtube(true)]
      : [403, { code: 'confirmation_required', detail: 'Bitte bestätigen' }]
  answers['POST confirm/'] = () => {
    confirmed = true
    return [200, session(['youtube.manage_youtube'])]
  }
  fireEvent.click(await screen.findByRole('button', { name: 'Sendesperre aufheben' }))
  fireEvent.click(lastButton())
  fireEvent.change(await screen.findByLabelText('Passwort'), { target: { value: 'geheim' } })
  fireEvent.click(await screen.findByRole('button', { name: 'Bestätigen' }))
  await screen.findByText(/Es wurde nichts gestartet/)
  const calls = sent.filter((item) => item.path.endsWith('/writes/'))
  expect(calls.map((item) => item.body)).toEqual([{ enabled: true }, { enabled: true }])
  expect(calls.every((item) => item.csrf === 'marke')).toBe(true)
})

test('Abbrechen der Passwortabfrage führt nichts aus', async () => {
  openYouTube(['youtube.manage_youtube'])
  answers['POST youtube/connections/1/writes/'] = [403, { code: 'confirmation_required' }]
  fireEvent.click(await screen.findByRole('button', { name: 'Sendesperre aufheben' }))
  fireEvent.click(lastButton())
  await screen.findByLabelText('Passwort')
  // Das Feld steht schon im Dokument, bevor der Dialog offen und bedienbar ist.
  fireEvent.click(await screen.findByRole('button', { name: 'Abbrechen' }))
  await waitFor(() => {
    expect(screen.queryByLabelText('Passwort')).toBeNull()
  })
  expect(sent.filter((item) => item.path.endsWith('/writes/'))).toHaveLength(1)
  expect(screen.queryByRole('alert')).toBeNull()
})

test('ausstehende Freischaltung ist sichtbar, ohne Recht fehlen die Aktionen', async () => {
  openYouTube([])
  expect(await screen.findByText('Livestreams von YouTube freigeschaltet')).toBeTruthy()
  expect(screen.getAllByText('Noch nicht freigeschaltet, bis zu 24 Stunden.').length).toBe(2)
  expect(screen.queryByRole('button', { name: 'Sendesperre aufheben' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Not-Aus' })).toBeNull()
  expect(screen.queryByRole('link', { name: 'Protokoll' })).toBeNull()
})

test('eine abgelaufene Sitzung führt zur Anmeldung zurück', async () => {
  openYouTube([])
  answers['GET youtube/'] = () => {
    answers['GET session/'] = [200, session(null)]
    return [401, { code: 'not_authenticated', detail: 'Anmeldung nötig' }]
  }
  expect(await screen.findByRole('button', { name: 'Anmelden' })).toBeTruthy()
})

test('Abweichungen lassen sich setzen und spurlos aufheben', () => {
  const changed = withValue({ video: { fps: 25 } }, 'display', 'title', 'Neu')
  expect(changed).toEqual({ video: { fps: 25 }, display: { title: 'Neu' } })
  expect(withoutValue(changed, 'display', 'title')).toEqual({ video: { fps: 25 } })
})

test('Feldfehler, Schlüssel und Zahlen sind lesbar', () => {
  expect(fieldErrors({ video: { bitrate_kbps: ['zu klein'] }, name: ['fehlt'] })).toEqual([
    { path: 'video.bitrate_kbps', text: 'zu klein' },
    { path: 'name', text: 'fehlt' },
  ])
  expect(intentKey()).toMatch(/^[0-9a-f]{32}$/)
  expect(intentKey()).not.toBe(intentKey())
  expect(bytes(null)).toBe('keine Angabe')
  expect(bytes(1_678_778)).toBe('1,7 MB')
  expect(duration(300)).toBe('5 min')
  expect(duration(3661)).toBe('1 h 1 min')
  expect(plain([])).toBe('leer')
  expect(plain(false)).toBe('nein')
})

test('ungespeicherte Änderungen gehen beim Seitenwechsel nicht unbemerkt verloren', () => {
  window.history.replaceState(null, '', '/control/a/')
  const release = guardLeaving(() => false)
  navigate('/control/b/')
  expect(window.location.pathname).toBe('/control/a/')
  release()
  navigate('/control/b/')
  expect(window.location.pathname).toBe('/control/b/')
})

test('scheitert auch die Sitzungsprüfung, steht das über dem alten Stand', async () => {
  answers['GET session/'] = [200, session([])]
  answers['GET youtube/'] = [401, { code: 'not_authenticated', detail: 'Abgelaufen' }]
  window.history.replaceState(null, '', '/control/youtube/')
  render(<ControlCenter />)
  await screen.findByRole('button', { name: 'Abmelden' })
  answers['GET session/'] = [503, { detail: 'Server startet' }]
  fireEvent.click(await screen.findByRole('button', { name: 'Erneut laden' }))
  await screen.findByRole('button', { name: 'Anmeldung erneut prüfen' })
})

test('eine im Hintergrund geöffnete Seite lädt beim Sichtbarwerden genau einmal', async () => {
  answers['GET session/'] = [200, session([])]
  answers['GET youtube/'] = [200, youtube(false)]
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
  window.history.replaceState(null, '', '/control/youtube/')
  render(<ControlCenter />)
  await screen.findByText('Wird geladen …')
  const calls = () => sent.filter((item) => item.path === 'youtube/').length
  expect(calls()).toBe(0)
  hidden.mockReturnValue(false)
  document.dispatchEvent(new Event('visibilitychange'))
  document.dispatchEvent(new Event('visibilitychange'))
  await screen.findAllByText(/Kanal A/)
  expect(calls()).toBe(1)
})

test('eine auf YouTube noch offene Sendung gilt nicht als sauber beendet', () => {
  const run = { active: false, state: 'ended', error: '', probe: null }
  const tone = (external: string | null) =>
    runTone({ ...run, youtube: external && { external } } as unknown as Run)
  expect([tone(null), tone('closed'), tone('open'), tone('unknown')]).toEqual([
    'ok',
    'ok',
    'warn',
    'bad',
  ])
})
