import { useEffect, useState } from 'react'

/** Serverbasierte Uhr: unabhängig von einer falsch gestellten Uhr des Anzeigegeräts. */
export interface ServerClock {
  server: number
  local: number
}

export function useNow(clock: ServerClock | null, intervalMs = 1000): number {
  const [tick, setTick] = useState(() => performance.now())
  useEffect(() => {
    const timer = window.setInterval(() => {
      setTick(performance.now())
    }, intervalMs)
    return () => {
      window.clearInterval(timer)
    }
  }, [intervalMs])
  if (!clock) return performance.timeOrigin + tick
  return clock.server + Math.max(0, tick - clock.local)
}
