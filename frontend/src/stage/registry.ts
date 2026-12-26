import { type ComponentType, lazy } from 'react'
import type { StageModuleProps } from './types'

/** Darstellungen der Fachmodule; Schlüssel wie DashboardModule.component im Backend. */
export const COMPONENTS: Record<string, ComponentType<StageModuleProps>> = {
  pegel: lazy(() => import('../dashboards/hydrology/PegelStage')),
}
