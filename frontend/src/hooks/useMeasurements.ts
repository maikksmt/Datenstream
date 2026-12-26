import { useEffect, useState } from 'react'
import { fetchMeasurements } from '../api/client'
import type { MeasurementPage } from '../api/types'

export interface MeasurementState {
  page: MeasurementPage | null
  failed: boolean
}

/** Verlauf der Fokusstation; alte Anfragen werden beim Wechsel abgebrochen. */
export function useMeasurements(
  seriesId: string | undefined,
  revision: string | undefined,
): MeasurementState {
  const [state, setState] = useState<MeasurementState>({ page: null, failed: false })
  useEffect(() => {
    if (!seriesId) return
    const controller = new AbortController()
    fetchMeasurements(seriesId, controller.signal)
      .then((page) => {
        setState({ page, failed: false })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState((previous) => ({ ...previous, failed: true }))
      })
    return () => {
      controller.abort()
    }
  }, [seriesId, revision])
  // Daten einer anderen Station nie unter dem neuen Namen zeigen.
  return state.page?.time_series_id === seriesId ? state : { page: null, failed: state.failed }
}
