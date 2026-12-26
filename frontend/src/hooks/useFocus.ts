import { useEffect, useMemo, useState } from 'react'
import { fetchStation } from '../api/client'
import type { FocusEntry, StationDetail } from '../api/types'

/** Geeignete Stationen; gibt es keine, wenigstens solche mit bekanntem Wert. */
export function rotationList(entries: readonly FocusEntry[]): FocusEntry[] {
  const suitable = entries.filter((entry) => entry.suitable)
  return suitable.length > 0 ? suitable : entries.filter((entry) => entry.level.value !== null)
}

/** Wechselt im festen Takt; Polls setzen weder Takt noch Station zurück. */
export function useRotation(
  entries: readonly FocusEntry[],
  seconds: number,
  paused: boolean,
): FocusEntry | null {
  const list = useMemo(() => rotationList(entries), [entries])
  const [step, setStep] = useState(0)
  const active = !paused && list.length > 1
  useEffect(() => {
    if (!active) return
    const timer = window.setInterval(() => {
      setStep((value) => value + 1)
    }, seconds * 1000)
    return () => {
      window.clearInterval(timer)
    }
  }, [active, seconds])
  return list[step % Math.max(1, list.length)] ?? null
}

export function entryFromStation(detail: StationDetail): FocusEntry | null {
  if (!detail.level) return null
  const series = detail.series.find((item) => item.id === detail.level?.time_series_id)
  return {
    station: detail,
    level: detail.level,
    change: detail.change,
    suitable: false,
    references: (series?.references ?? []).filter(
      (item) =>
        ['MNW', 'MW', 'MHW', 'MTnw', 'MThw'].includes(item.code) && item.unit === series?.unit,
    ),
  }
}

export interface Selection {
  id: string
  entry: FocusEntry | null
  failed: boolean
}

/** Frei gewählte Station; wird mit jedem neuen Snapshot aktualisiert. */
export function useSelection(id: string | null, revision: string | undefined): Selection | null {
  const [loaded, setLoaded] = useState<Selection | null>(null)
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    fetchStation(id, controller.signal)
      .then((detail) => {
        setLoaded({ id, entry: entryFromStation(detail), failed: false })
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setLoaded((previous) =>
          previous?.id === id ? { ...previous, failed: true } : { id, entry: null, failed: true },
        )
      })
    return () => {
      controller.abort()
    }
  }, [id, revision])
  if (!id) return null
  return loaded?.id === id ? loaded : { id, entry: null, failed: false }
}
