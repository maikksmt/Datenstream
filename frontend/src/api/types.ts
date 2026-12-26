import type { components } from './schema'

type S = components['schemas']

export type Dashboard = S['Dashboard']
export type DashboardCatalog = S['DashboardCatalog']
export type FeatureCollection = S['FeatureCollection']
export type Feature = S['Feature']
export type FocusEntry = S['FocusEntry']
export type RankingEntry = S['RankingEntry']
export type Level = S['Level']
export type Change = S['Change']
export type Reference = S['Reference']
export type StationDetail = S['StationDetail']
export type MeasurementPage = S['MeasurementPage']
export type SystemState = Dashboard['system_state']
export type ReferenceState = Level['reference_state']

export interface Snapshot {
  dashboard: Dashboard
  map: FeatureCollection
}
