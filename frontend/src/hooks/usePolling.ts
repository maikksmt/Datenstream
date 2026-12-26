import { useEffect, useState } from 'react'
import { PUBLIC_SOURCE, type SnapshotSource, fetchSnapshot } from '../api/client'
import type { Snapshot } from '../api/types'
import type { ServerClock } from './useNow'

const DEFAULT_REFRESH_S = 30
const MAX_DELAY_MS = 300_000

export interface PollState {
  snapshot: Snapshot | null
  clock: ServerClock | null
  failures: number
  /** Serverzeit des letzten erfolgreichen Abrufs */
  receivedAt: number | null
}

const INITIAL: PollState = { snapshot: null, clock: null, failures: 0, receivedAt: null }

export function nextDelay(
  refreshSeconds: number,
  failures: number,
  random = Math.random(),
): number {
  const base = refreshSeconds * 1000
  if (failures === 0) return base
  // Erst zügig, dann mit wachsendem Abstand und Streuung erneut versuchen.
  return Math.min(MAX_DELAY_MS, 5000 * 2 ** (failures - 1)) * (0.75 + random / 2)
}

/**
 * Fragt den Snapshot ohne Überschneidung ab; letzte Daten bleiben bei Fehlern erhalten.
 * Eine andere revision (geänderte Einstellungen) löst sofort einen neuen Abruf aus.
 */
export function usePolling(source: SnapshotSource = PUBLIC_SOURCE, revision = ''): PollState {
  const [state, setState] = useState<PollState>(INITIAL)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let running = false
    let failures = 0
    let refresh = DEFAULT_REFRESH_S

    const poll = async () => {
      if (running) return
      running = true
      window.clearTimeout(timer)
      try {
        const snapshot = await fetchSnapshot(controller.signal, source)
        failures = 0
        refresh = snapshot.dashboard.refresh_seconds
        const server = Date.parse(snapshot.dashboard.server_time)
        setState({
          snapshot,
          clock: { server, local: performance.now() },
          failures,
          receivedAt: server,
        })
      } catch {
        if (controller.signal.aborted) return
        failures += 1
        const count = failures
        setState((previous) => ({ ...previous, failures: count }))
      } finally {
        running = false
      }
      timer = window.setTimeout(() => void poll(), nextDelay(refresh, failures))
    }

    const reconnect = () => void poll()
    window.addEventListener('online', reconnect)
    void poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      window.removeEventListener('online', reconnect)
    }
  }, [source, revision])

  return state
}
