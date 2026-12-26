import type {
  DashboardCatalog,
  Dashboard,
  FeatureCollection,
  MeasurementPage,
  Snapshot,
  StationDetail,
} from './types'

const BASE = '/api/v1'
export const TIMEOUT_MS = 12_000
const MAX_PAGES = 20

export class ApiError extends Error {
  readonly status: number

  constructor(status: number) {
    super(`API antwortete mit HTTP ${String(status)}`)
    this.status = status
  }
}

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  const response = await fetch(path, {
    headers: { Accept: 'application/json' },
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  if (!response.ok) throw new ApiError(response.status)
  return (await response.json()) as T
}

/** Herkunft eines Anzeigestands: öffentliche Ansicht, laufende Sitzung oder Profilvorschau. */
export interface SnapshotSource {
  dashboard: string
  features: string
}

export const PUBLIC_SOURCE: SnapshotSource = {
  dashboard: `${BASE}/hydrology/dashboard/`,
  features: `${BASE}/hydrology/stations.geojson`,
}

/** Kennzahlen und Karte gehören zum selben Snapshot und werden nur gemeinsam übernommen. */
export async function fetchSnapshot(
  signal?: AbortSignal,
  source: SnapshotSource = PUBLIC_SOURCE,
): Promise<Snapshot> {
  const dashboard = await get<Dashboard>(source.dashboard, signal)
  const query = new URLSearchParams({ snapshot: dashboard.snapshot_id })
  const map = await get<FeatureCollection>(`${source.features}?${query.toString()}`, signal)
  return { dashboard, map }
}

export function fetchCatalog(signal?: AbortSignal): Promise<DashboardCatalog> {
  return get(`${BASE}/dashboards/`, signal)
}

export function fetchStation(id: string, signal?: AbortSignal): Promise<StationDetail> {
  return get(`${BASE}/hydrology/stations/${encodeURIComponent(id)}/`, signal)
}

/** Lädt das 24-h-Fenster einschließlich aller Folgeseiten. */
export async function fetchMeasurements(
  seriesId: string,
  signal?: AbortSignal,
): Promise<MeasurementPage> {
  const path = `${BASE}/hydrology/timeseries/${encodeURIComponent(seriesId)}/measurements/`
  const first = await get<MeasurementPage>(path, signal)
  const results = [...first.results]
  let next = first.next
  for (let page = 1; next && page < MAX_PAGES; page += 1) {
    // Nur Pfad und Abfrage übernehmen: Folgeseiten bleiben immer auf dem eigenen Server.
    const url = new URL(next, window.location.origin)
    const following = await get<MeasurementPage>(url.pathname + url.search, signal)
    results.push(...following.results)
    next = following.next
  }
  return { ...first, next, results }
}
