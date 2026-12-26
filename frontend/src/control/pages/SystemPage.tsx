import { useState } from 'react'
import { call } from '../api'
import type { Overview, System } from '../api'
import { useSession } from '../context'
import { ago, at, bytes, count, duration, number } from '../format'
import { Badge, ConfirmButton, Facts, Loaded, Notice, Panel, Table, useAction } from '../ui'
import { useResource } from '../useResource'

const TABLES: Record<string, string> = {
  measurements: 'Messwerte',
  revisions: 'Korrekturen',
  hourly: 'Stundenwerte',
  daily: 'Tageswerte',
  imports: 'Importprotokolle',
  events: 'Sitzungsprotokolle',
}

export function SystemPage() {
  const resource = useResource<System>('system/', 5000)
  return (
    <>
      <h1>System</h1>
      <Loaded resource={resource}>
        {(data) => (
          <>
            {data.warnings.length > 0 && (
              <Notice tone="warn">
                <ul>
                  {data.warnings.map((item) => (
                    <li key={item.key}>{item.text}</li>
                  ))}
                </ul>
              </Notice>
            )}
            <Services data={data} />
            <Backups data={data} reload={resource.reload} />
            <Notifications data={data} reload={resource.reload} />
            <Runners data={data} reload={resource.reload} />
            <Schedules />
            <Panel title="Server">
              <Facts
                items={[
                  ['Laufzeit seit Rechnerstart', duration(data.host.uptime_seconds)],
                  ['Prozessorkerne', count(data.host.cpu_count)],
                  ['Last (1 min)', number(data.host.load_1m)],
                  [
                    'Arbeitsspeicher frei',
                    `${bytes(data.host.memory_available)} von ${bytes(data.host.memory_total)}`,
                  ],
                  [
                    'Speicherplatz frei',
                    `${bytes(data.host.disk_free)} von ${bytes(data.host.disk_total)}`,
                  ],
                  [
                    'Webdienst',
                    `${number(data.web_container.cpu_percent, '% CPU')}, ${bytes(data.web_container.memory_bytes)}`,
                  ],
                  [
                    'Worker',
                    data.worker_container
                      ? `${number(data.worker_container.cpu_percent, '% CPU')}, ${bytes(data.worker_container.memory_bytes)} (${ago(data.worker_sampled_at)})`
                      : 'keine Angabe',
                  ],
                  ['Programmversion', data.version],
                ]}
              />
            </Panel>
            <Database data={data} />
          </>
        )}
      </Loaded>
    </>
  )
}

function Services({ data }: { data: System }) {
  const beat = (label: string, item: System['heartbeats']['beat']) => ({
    label,
    ok: item.ok,
    text: item.at ? `letztes Signal ${ago(item.at)}` : 'noch kein Signal',
  })
  const queued = data.broker.queued
  const rows = [
    { label: 'Datenbank', ok: true, text: `${bytes(data.database.total_bytes)} belegt` },
    {
      label: 'Warteschlange',
      ok: data.broker.reachable,
      text: queued
        ? Object.entries(queued)
            .map(([name, size]) => `${name === 'celery' ? 'Import' : 'Steuerung'}: ${count(size)}`)
            .join(' · ')
        : 'nicht erreichbar',
    },
    { label: 'Cache', ok: data.cache_ok, text: data.cache_ok ? 'antwortet' : 'antwortet nicht' },
    beat('Zeitgeber', data.heartbeats.beat),
    beat('Import-Worker', data.heartbeats.worker),
    beat('Steuerungs-Worker', data.heartbeats.control_worker),
  ]
  return (
    <Panel title="Dienste">
      <Table
        rows={rows}
        rowKey={(row) => row.label}
        empty=""
        columns={[
          { title: 'Dienst', cell: (row) => row.label },
          {
            title: 'Zustand',
            cell: (row) => (
              <Badge tone={row.ok ? 'ok' : 'bad'}>{row.ok ? 'in Ordnung' : 'gestört'}</Badge>
            ),
          },
          { title: 'Angabe', cell: (row) => row.text },
        ]}
      />
    </Panel>
  )
}

function Backups({ data, reload }: { data: System; reload: () => void }) {
  const { session } = useSession()
  const { run, busy, feedback } = useAction()
  const { backups } = data
  const pending = backups.runs.some((row) => row.state === 'requested' || row.state === 'running')
  const tone = { requested: 'idle', running: 'idle', succeeded: 'ok', failed: 'bad' } as const
  if (!backups.enabled) {
    return (
      <Panel title="Sicherungen">
        <p>
          Automatische Sicherungen laufen nur im Produktionsbetrieb. Hier ist der Sicherungsdienst
          nicht eingerichtet.
        </p>
      </Panel>
    )
  }
  return (
    <Panel title="Sicherungen">
      <p>
        Täglich um {backups.time} Uhr, Restore-Probe alle {count(backups.verify_days)} Tage.{' '}
        {backups.external
          ? 'Eine verschlüsselte Kopie geht an das externe Ziel.'
          : 'Es ist kein externes Ziel eingerichtet, die Sicherungen liegen nur auf diesem Server.'}
      </p>
      <Table
        rows={backups.runs}
        rowKey={(row) => String(row.id)}
        empty="Noch keine Sicherung."
        columns={[
          { title: 'Zeit', cell: (row) => at(row.finished_at ?? row.requested_at) },
          {
            title: 'Zustand',
            cell: (row) => (
              <>
                <Badge tone={tone[row.state]}>{row.state_label}</Badge>
                {row.error && ` ${row.error}`}
              </>
            ),
          },
          { title: 'Größe', cell: (row) => bytes(row.size_bytes) },
          { title: 'Extern', cell: (row) => (row.external_at ? 'kopiert' : 'nein') },
          {
            title: 'Restore geprüft',
            cell: (row) =>
              row.verified_at
                ? row.verified_from === 'external'
                  ? 'ja, aus externer Kopie'
                  : 'ja, aus lokaler Datei'
                : 'nicht bei diesem Lauf',
          },
        ]}
      />
      {session.user?.role === 'Administrator' && (
        <button
          disabled={busy || pending}
          onClick={() => {
            void run(() => call('POST', 'system/backup/'), 'Sicherung angefordert.').then(reload)
          }}
        >
          {pending ? 'Sicherung läuft …' : 'Jetzt sichern'}
        </button>
      )}
      {feedback}
    </Panel>
  )
}

const CHANNELS = { ntfy: 'ntfy', email: 'E-Mail' } as const

function Notifications({ data, reload }: { data: System; reload: () => void }) {
  const { session } = useSession()
  const { run, busy, feedback } = useAction()
  const { notifications } = data
  const test = notifications.last_test
  return (
    <Panel title="Benachrichtigung">
      <Facts
        items={[
          [
            'Wege',
            notifications.channels.length
              ? notifications.channels.map((name) => CHANNELS[name]).join(', ')
              : 'nicht eingerichtet',
          ],
          [
            'Externe Ausfallmeldung',
            !notifications.heartbeat
              ? 'nicht eingerichtet'
              : notifications.heartbeat_at
                ? `letztes Lebenszeichen angenommen ${ago(notifications.heartbeat_at)}`
                : 'Lebenszeichen wird nicht angenommen',
          ],
          [
            'Letzte Testmeldung',
            test
              ? `${at(test.at)}: ${test.error || 'zugestellt'}`
              : 'keine in den letzten 24 Stunden',
          ],
        ]}
      />
      <Table
        rows={notifications.alerts}
        rowKey={(row) => row.key}
        empty="Keine offene Störung."
        columns={[
          { title: 'Störung', cell: (row) => row.text },
          { title: 'Seit', cell: (row) => at(row.opened_at) },
          {
            title: 'Gemeldet',
            cell: (row) =>
              row.delivery_error ||
              (row.notified_at
                ? at(row.notified_at)
                : row.reportable
                  ? 'noch nicht'
                  : 'nur Anzeige'),
          },
        ]}
      />
      {session.user?.role === 'Administrator' && notifications.channels.length > 0 && (
        <button
          disabled={busy}
          onClick={() => {
            void run(() => call('POST', 'system/notify-test/'), 'Testmeldung wird gesendet.').then(
              reload,
            )
          }}
        >
          Testmeldung senden
        </button>
      )}
      {feedback}
    </Panel>
  )
}

function Runners({ data, reload }: { data: System; reload: () => void }) {
  const { session } = useSession()
  const { run, busy, feedback } = useAction()
  const [limit, setLimit] = useState(String(data.capacity.limit))
  return (
    <Panel title="Runner für Browser und Encoder">
      <Table
        rows={data.runners}
        rowKey={(row) => row.name}
        empty="Kein Runner hat sich gemeldet."
        columns={[
          { title: 'Name', cell: (row) => row.name },
          {
            title: 'Zustand',
            cell: (row) => (
              <Badge tone={row.online ? 'ok' : 'bad'}>
                {row.online ? 'verbunden' : `zuletzt ${ago(row.heartbeat_at)}`}
              </Badge>
            ),
          },
          {
            title: 'Belegt',
            cell: (row) => `${count(row.active_runs)} von ${count(row.capacity)}`,
          },
          { title: 'Speicher', cell: (row) => bytes(row.metrics.memory_bytes) },
          {
            title: 'Platz für Aufnahmen',
            cell: (row) => bytes(row.metrics.recordings_free_bytes),
          },
          { title: 'Gestartet', cell: (row) => at(row.started_at) },
          { title: 'Version', cell: (row) => row.version },
        ]}
      />
      {session.user?.role === 'Administrator' && (
        <form
          className="cc-inline"
          onSubmit={(event) => {
            event.preventDefault()
            void run(
              () => call('PUT', 'system/parallel/', { max_parallel: Number(limit) }),
              'Grenze gespeichert.',
            ).then(reload)
          }}
        >
          <label className="cc-field">
            <span>Höchstens gleichzeitige Streams</span>
            <input
              type="number"
              min={1}
              max={16}
              required
              value={limit}
              onChange={(event) => {
                setLimit(event.target.value)
              }}
            />
          </label>
          <button disabled={busy}>Speichern</button>
        </form>
      )}
      <p className="cc-soft">
        Wirksam sind höchstens so viele Plätze, wie die verbundenen Runner anbieten.
      </p>
      {feedback}
    </Panel>
  )
}

function Schedules() {
  const { can } = useSession()
  const overview = useResource<Overview>('overview/')
  const { run, busy, feedback } = useAction()
  const paused = overview.data?.schedules_paused
  if (paused === undefined) return null
  return (
    <Panel
      title="Zeitpläne"
      aside={
        <Badge tone={paused ? 'warn' : 'ok'}>{paused ? 'alle angehalten' : 'in Betrieb'}</Badge>
      }
    >
      <ConfirmButton
        label={paused ? 'Zeitpläne fortsetzen' : 'Alle Zeitpläne anhalten'}
        title={paused ? 'Zeitpläne fortsetzen?' : 'Alle Zeitpläne anhalten?'}
        disabled={busy || !can('operate')}
        onConfirm={() => {
          void run(
            () => call('POST', 'schedules/pause/', { paused: !paused }),
            'Gespeichert.',
          ).then(overview.reload)
        }}
      >
        <p>
          {paused
            ? 'Freigegebene Zeitpläne starten ihre künftigen Termine wieder von selbst.'
            : 'Bis zur Fortsetzung startet nichts von selbst. Laufende Sitzungen bleiben bestehen.'}
        </p>
      </ConfirmButton>
      {feedback}
    </Panel>
  )
}

function Database({ data }: { data: System }) {
  const { growth } = data
  return (
    <Panel title="Datenbank">
      <Table
        rows={Object.entries(data.database.tables)}
        rowKey={([name]) => name}
        empty=""
        columns={[
          { title: 'Bereich', cell: ([name]) => TABLES[name] ?? name },
          { title: 'Tabelle', cell: ([, item]) => bytes(item.table_bytes) },
          { title: 'Indizes', cell: ([, item]) => bytes(item.index_bytes) },
          { title: 'Zeilen (Schätzung)', cell: ([, item]) => count(item.rows_estimate) },
          { title: 'Tote Zeilen', cell: ([, item]) => count(item.dead_rows) },
        ]}
      />
      <Facts
        items={[
          [
            'Wachstum je Tag',
            growth.bytes_per_day === null
              ? 'noch zu wenige Tagesproben'
              : bytes(growth.bytes_per_day),
          ],
          [
            'Hochrechnung auf ein Jahr',
            growth.bytes_in_365_days === null
              ? 'noch nicht möglich'
              : `${bytes(growth.bytes_in_365_days)} zusätzlich (grobe Schätzung)`,
          ],
          [
            'Grundlage',
            `${count(growth.samples)} Proben über ${number(growth.basis_days, 'Tage')}`,
          ],
        ]}
      />
      <p className="cc-soft">{growth.method}</p>
    </Panel>
  )
}
