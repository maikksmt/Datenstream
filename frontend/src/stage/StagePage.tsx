import { Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { get } from '../api/client'
import { useNow } from '../hooks/useNow'
import { StreamStage } from '../layouts/StreamStage'
import { formatClock, formatDay, setZone } from '../lib/format'
import { COMPONENTS } from './registry'
import type { Health, StageState } from './types'

const POLL_MS = 3000

function useStageState(base: string): { state: StageState | null; failures: number } {
  const [state, setState] = useState<StageState | null>(null)
  const [failures, setFailures] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    const poll = async () => {
      try {
        const next = await get<StageState>(`${base}state/`, controller.signal)
        setZone(next.display.timezone)
        // Unverändertes behält seine Identität; so bleibt die Anzeige ruhig.
        setState((old) => (JSON.stringify(old) === JSON.stringify(next) ? old : next))
        setFailures(0)
      } catch {
        if (controller.signal.aborted) return
        setFailures((count) => count + 1)
      }
      timer = window.setTimeout(() => void poll(), POLL_MS)
    }
    void poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [base])
  return { state, failures }
}

/**
 * Der Runner liest den Seitentitel. Er zählt nur weiter, wenn der Browser tatsächlich
 * zeichnet; eine eingefrorene Seite fällt dadurch auf.
 */
function useHeartbeat(health: Health) {
  const beat = useRef(0)
  useEffect(() => {
    let frame = 0
    const tick = () => {
      frame = window.requestAnimationFrame(() => {
        beat.current += 1
        document.title = `datenstream:${health}:${String(beat.current)}`
      })
    }
    tick()
    const timer = window.setInterval(tick, 2000)
    return () => {
      window.clearInterval(timer)
      window.cancelAnimationFrame(frame)
    }
  }, [health])
}

function Maintenance({ title, text }: { title: string; text: string }) {
  const now = useNow(null)
  return (
    <section className="maintenance" role="status">
      <h1>{title}</h1>
      {text && <p>{text}</p>}
      <div className="clock">
        <time>{formatClock(now)}</time>
        <span>{formatDay(now)}</span>
      </div>
    </section>
  )
}

/** Ansicht für Runner (/stage/run/) und Vorschau im Control Center (/stage/preview/). */
export default function StagePage({ preview, id }: { preview: boolean; id: string }) {
  const base = preview ? `/api/control/profiles/${id}/preview/` : `/stage-api/${id}/`
  const { state, failures } = useStageState(base)
  const [moduleHealth, setModuleHealth] = useState<Health>('loading')
  const onHealth = useCallback((next: Health) => {
    setModuleHealth(next)
  }, [])
  const Module = state ? COMPONENTS[state.component] : undefined
  const health: Health = !state
    ? 'loading'
    : state.maintenance.active
      ? 'ready'
      : failures > 3 && moduleHealth === 'ready'
        ? 'stale'
        : moduleHealth
  useHeartbeat(health)

  return (
    <StreamStage>
      {(scale) => (
        <>
          {preview && <p className="preview-badge">Vorschau, keine Sendung</p>}
          {!state && failures > 0 && (
            <p className="home" role="alert">
              Die Anzeigedaten sind nicht erreichbar oder die Anmeldung ist abgelaufen.
            </p>
          )}
          {state?.maintenance.active && (
            <Maintenance title={state.maintenance.title} text={state.maintenance.text} />
          )}
          {state && !Module && <p className="home">Für dieses Modul fehlt die Darstellung.</p>}
          {state && Module && (
            <Suspense fallback={null}>
              <Module
                base={base}
                state={state}
                pixelRatio={Math.max(1, window.devicePixelRatio * scale)}
                onHealth={onHealth}
              />
            </Suspense>
          )}
        </>
      )}
    </StreamStage>
  )
}
