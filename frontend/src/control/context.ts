import { createContext, useContext } from 'react'
import type { Session } from './api'

export interface ControlSession {
  session: Session
  can: (permission: Permission) => boolean
  /** Sitzung abgelaufen: zurück zur Anmeldung */
  expired: () => void
  /** Führt eine Aktion aus und fragt vorher das Passwort ab, wenn der Server es verlangt. */
  confirmed: <T>(action: () => Promise<T>) => Promise<T>
  refresh: () => Promise<void>
}

export const PERMISSIONS = {
  audit: 'control.read_audit',
  configure: 'streams.configure_profile',
  operate: 'streams.operate_local',
  broadcast: 'streams.broadcast',
  sources: 'datasources.operate_source',
  retention: 'retention.manage_retention',
  youtube: 'youtube.manage_youtube',
} as const
export type Permission = keyof typeof PERMISSIONS

export const SessionContext = createContext<ControlSession | null>(null)

export function useSession(): ControlSession {
  const value = useContext(SessionContext)
  if (!value) throw new Error('Sitzung fehlt')
  return value
}
