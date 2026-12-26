import { useCallback, useEffect, useRef, useState } from 'react'
import { ControlError, call } from './api'
import { useSession } from './context'

export interface Resource<T> {
  data: T | null
  error: string | null
  /** Zeitpunkt des letzten erfolgreichen Abrufs */
  loadedAt: number | null
  reload: () => void
  set: (data: T) => void
}

/** Lädt eine Adresse, wiederholt nur bei sichtbarer Seite und behält bei Fehlern den Stand. */
export function useResource<T>(path: string | null, everyMs = 0): Resource<T> {
  const { expired } = useSession()
  const [state, setState] = useState<{
    path: string | null
    data: T | null
    error: string | null
    loadedAt: number | null
  }>({ path, data: null, error: null, loadedAt: null })
  const [turn, setTurn] = useState(0)
  const version = useRef(0)

  useEffect(() => {
    if (path === null) return
    const controller = new AbortController()
    let timer = 0
    let running = false
    let loaded = false
    const load = async () => {
      if (running) return
      if (!document.hidden) {
        running = true
        const started = version.current
        try {
          const data = await call<T>('GET', path, undefined, controller.signal)
          // Eine Antwort von vor einer Änderung darf deren Ergebnis nicht überschreiben.
          loaded = true
          if (version.current === started) {
            setState({ path, data, error: null, loadedAt: Date.now() })
          }
        } catch (error) {
          if (controller.signal.aborted) return
          if (error instanceof ControlError && error.status === 401) {
            expired()
          }
          const text = error instanceof Error ? error.message : 'Unbekannter Fehler'
          setState((old) => ({
            path,
            data: old.path === path ? old.data : null,
            error: text,
            loadedAt: old.path === path ? old.loadedAt : null,
          }))
        } finally {
          running = false
        }
      }
      if (everyMs > 0 && !controller.signal.aborted) timer = window.setTimeout(run, everyMs)
    }
    const run = () => {
      void load()
    }
    const wake = () => {
      // Im Hintergrund geöffnet: Auch einmalige Abrufe holen den ersten Stand hier nach.
      if (document.hidden || (everyMs === 0 && loaded)) return
      window.clearTimeout(timer)
      run()
    }
    run()
    document.addEventListener('visibilitychange', wake)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', wake)
    }
  }, [path, everyMs, turn, expired])

  const reload = useCallback(() => {
    setTurn((value) => value + 1)
  }, [])
  const set = useCallback(
    (data: T) => {
      version.current += 1
      setState({ path, data, error: null, loadedAt: Date.now() })
    },
    [path],
  )
  const current = state.path === path ? state : { data: null, error: null, loadedAt: null }
  return { data: current.data, error: current.error, loadedAt: current.loadedAt, reload, set }
}
