import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchMeasurements, fetchSnapshot } from '../src/api/client'
import type { FocusEntry } from '../src/api/types'
import { useRotation } from '../src/hooks/useFocus'
import { useMeasurements } from '../src/hooks/useMeasurements'
import { usePolling } from '../src/hooks/usePolling'

type Handler = (url: string, signal: AbortSignal) => unknown

function mockFetch(handler: Handler) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const body = await handler(input as string, init?.signal as AbortSignal)
    return body instanceof Response ? body : Response.json(body)
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

const urls = (mock: ReturnType<typeof mockFetch>) => mock.mock.calls.map(([url]) => url as string)
const dashboard = {
  snapshot_id: 'S 1',
  server_time: '2026-01-15T12:00:00Z',
  refresh_seconds: 30,
}
const flush = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms))

beforeEach(() => {
  vi.useFakeTimers()
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('API-Client', () => {
  it('lädt die Karte zum selben Snapshot', async () => {
    const mock = mockFetch((url) => (url.includes('geojson') ? { features: [] } : dashboard))
    await fetchSnapshot()
    expect(urls(mock)[1]).toBe('/api/v1/hydrology/stations.geojson?snapshot=S+1')
  })

  it('folgt allen Seiten, aber nur auf dem eigenen Server', async () => {
    const mock = mockFetch((url) =>
      url.includes('cursor=2')
        ? { next: null, results: [{ value: '2' }] }
        : { next: 'http://fremd.example/api/v1/x/?cursor=2', results: [{ value: '1' }] },
    )
    const page = await fetchMeasurements('abc')
    expect(page.results.map((item) => item.value)).toEqual(['1', '2'])
    expect(urls(mock)[1]).toBe('/api/v1/x/?cursor=2')
  })
})

describe('usePolling', () => {
  it('behält bei Fehlern die letzten Daten und erholt sich', async () => {
    let broken = false
    mockFetch((url) => {
      if (broken) return new Response('', { status: 503 })
      return url.includes('geojson') ? { features: [] } : dashboard
    })
    const { result } = renderHook(() => usePolling())
    await flush()
    expect(result.current).toMatchObject({
      failures: 0,
      receivedAt: Date.parse(dashboard.server_time),
    })

    broken = true
    await flush(30_000)
    expect(result.current.failures).toBe(1)
    await flush(8000)
    expect(result.current.failures).toBe(2)
    expect(result.current.snapshot?.dashboard.snapshot_id).toBe('S 1')

    broken = false
    await flush(15_000)
    expect(result.current.failures).toBe(0)
  })

  it('startet keine zweite Abfrage, solange eine läuft, und bricht beim Verlassen ab', async () => {
    const signals: AbortSignal[] = []
    const mock = mockFetch((_url, signal) => {
      signals.push(signal)
      return new Promise((_resolve, reject) => {
        signal.addEventListener('abort', () => {
          reject(new DOMException('abgebrochen', 'AbortError'))
        })
      })
    })
    const { unmount } = renderHook(() => usePolling())
    window.dispatchEvent(new Event('online'))
    await flush(5000)
    expect(mock).toHaveBeenCalledTimes(1)
    unmount()
    expect(signals[0]?.aborted).toBe(true)
    await flush(60_000)
    expect(mock).toHaveBeenCalledTimes(1)
  })
})

describe('useRotation', () => {
  const entries = (names: string[]) =>
    names.map(
      (name) => ({ station: { name }, suitable: true, level: { value: '1' } }) as FocusEntry,
    )

  it('wechselt im Takt, unabhängig von neuen Snapshots, und lässt sich anhalten', async () => {
    const { result, rerender } = renderHook(
      ({ paused }) => useRotation(entries(['a', 'b']), 30, paused),
      { initialProps: { paused: false } },
    )
    const name = () => result.current?.station.name
    expect(name()).toBe('a')
    await flush(20_000)
    rerender({ paused: false }) // neuer Snapshot mitten im Takt
    await flush(10_000)
    expect(name()).toBe('b')
    rerender({ paused: true })
    await flush(90_000)
    expect(name()).toBe('b')
  })

  it('kommt mit einer leeren Liste zurecht', () => {
    expect(renderHook(() => useRotation([], 30, false)).result.current).toBeNull()
  })
})

describe('useMeasurements', () => {
  it('zeigt nie den Verlauf einer anderen Station', async () => {
    mockFetch((url) =>
      url.includes('/b/')
        ? new Promise(() => undefined)
        : { time_series_id: 'a', next: null, results: [] },
    )
    const { result, rerender } = renderHook(({ id }) => useMeasurements(id, 's'), {
      initialProps: { id: 'a' },
    })
    await flush()
    expect(result.current.page?.time_series_id).toBe('a')
    rerender({ id: 'b' })
    expect(result.current.page).toBeNull()
  })
})
