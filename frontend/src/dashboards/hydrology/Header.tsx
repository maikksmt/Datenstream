import type { Dashboard } from '../../api/types'
import { formatClock, formatCount, formatDay, formatTime, zoneNote } from '../../lib/format'

export interface Notice {
  tone: 'ok' | 'info' | 'warn'
  symbol: string
  short: string
  text: string | null
}

export const OFFLINE_AFTER = 2

export function noticeFor(
  dashboard: Dashboard | null,
  failures: number,
  receivedAt: number | null,
): Notice {
  if (!dashboard) {
    return failures > 0
      ? {
          tone: 'warn',
          symbol: '!',
          short: 'Keine Verbindung',
          text: 'Der Datenserver ist nicht erreichbar. Die Verbindung wird automatisch erneut versucht.',
        }
      : { tone: 'info', symbol: '…', short: 'Verbinde', text: 'Daten werden geladen.' }
  }
  if (failures >= OFFLINE_AFTER) {
    const since = receivedAt === null ? '' : ` von ${formatTime(receivedAt)} Uhr`
    return {
      tone: 'warn',
      symbol: '!',
      short: 'Offline',
      text: `Keine Verbindung zum Datenserver. Gezeigt wird der letzte Stand${since}; Werte altern weiter.`,
    }
  }
  const { ready, expected } = dashboard.history
  switch (dashboard.system_state) {
    case 'initial':
      return {
        tone: 'info',
        symbol: '…',
        short: 'Erster Import',
        text: 'Noch keine Messwerte vorhanden. Nach dem ersten Import erscheinen sie hier automatisch.',
      }
    case 'degraded':
      return {
        tone: 'warn',
        symbol: '!',
        short: 'Abruf gestört',
        text: 'Der Abruf bei der Quelle ist gestört. Gezeigt werden die letzten bekannten Werte.',
      }
    case 'building':
      return {
        tone: 'info',
        symbol: '…',
        short: 'Historie im Aufbau',
        text: `Historie wird aufgebaut: ${formatCount(ready)} von ${formatCount(expected)} Reihen. Änderungen und Ranglisten sind noch unvollständig.`,
      }
    case 'ok':
      return { tone: 'ok', symbol: '✓', short: 'Abruf läuft', text: null }
  }
}

interface Props {
  title: string
  subtitle: string
  now: number
  demo: boolean
  notice: Notice
}

export function Header({ title, subtitle, now, demo, notice }: Props) {
  return (
    <header className="header">
      <div className="titles">
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {demo && <p className="demo-badge">DEMO: fiktive Daten, keine Messwerte</p>}
      <p className={`pill ${notice.tone}`} role="status">
        <span aria-hidden>{notice.symbol}</span> {notice.short}
      </p>
      <div className="clock">
        <time>
          {formatClock(now)}
          {zoneNote() === 'UTC' && ' UTC'}
        </time>
        <span>{formatDay(now)}</span>
      </div>
    </header>
  )
}
