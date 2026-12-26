import { useState } from 'react'
import { call } from '../api'
import type { DataSource, ImportRun } from '../api'
import { useSession } from '../context'
import { ago, at, count, duration } from '../format'
import { Badge, ConfirmButton, Facts, Loaded, Notice, Panel, Table, useAction } from '../ui'
import type { Tone } from '../ui'
import { useResource } from '../useResource'

const JOB: Record<DataSource['jobs'][number]['state'], [Tone, string]> = {
  ok: ['ok', 'planmäßig'],
  delayed: ['warn', 'überfällig'],
  failing: ['bad', 'fehlgeschlagen'],
  never: ['idle', 'noch nie'],
}
const RESULT: Record<ImportRun['status'], Tone> = {
  running: 'active',
  succeeded: 'ok',
  partial: 'warn',
  failed: 'bad',
  interrupted: 'bad',
}

export function SourcesPage() {
  const resource = useResource<{ results: DataSource[] }>('sources/', 10_000)
  return (
    <>
      <h1>Datenquellen</h1>
      <Loaded resource={resource}>
        {({ results }) =>
          results.map((source) => (
            <Source key={source.slug} source={source} reload={resource.reload} />
          ))
        }
      </Loaded>
    </>
  )
}

function Source({ source, reload }: { source: DataSource; reload: () => void }) {
  const { can } = useSession()
  const { run, busy, feedback } = useAction()
  const allowed = can('sources')
  const [shown, setShown] = useState(false)
  const act = (path: string, body: object, text: string) => {
    void run(() => call('POST', `sources/${source.slug}/${path}/`, body), text).then(reload)
  }
  const { cursor, budget } = source
  return (
    <Panel
      title={source.name}
      aside={
        <Badge tone={source.enabled ? 'ok' : 'idle'}>
          {source.enabled ? 'Abruf eingeschaltet' : 'Abruf ausgeschaltet'}
        </Badge>
      }
    >
      {source.blocked_reason && <Notice tone="warn">{source.blocked_reason}</Notice>}
      <Facts
        items={[
          ['Aktuell', count(source.fresh)],
          ['Veraltet', count(source.stale)],
          ['Ohne Wert', count(source.unknown)],
          ['Verlauf geladen', `${count(cursor.ready)} von ${count(cursor.expected)} Zeitreihen`],
          ['Verlauf geprüft bis', cursor.oldest_until ? at(cursor.oldest_until) : 'noch nicht'],
          ['Zeitreihen mit Fehler', count(cursor.with_error)],
          [
            'Abrufgrenze',
            `${count(budget.requests_per_minute)} Anfragen/min, ${count(budget.max_concurrency)} gleichzeitig`,
          ],
          ...(budget.paused_until
            ? ([['Pause auf Wunsch der Quelle bis', at(budget.paused_until)]] as [string, string][])
            : []),
          ...(source.license_name ? ([['Lizenz', source.license_name]] as [string, string][]) : []),
        ]}
      />
      <p className="cc-soft">{source.freshness_rule}</p>
      <Table
        rows={source.jobs}
        rowKey={(row) => row.job}
        empty="Keine Aufgaben."
        columns={[
          { title: 'Aufgabe', cell: (row) => row.label },
          {
            title: 'Zustand',
            cell: (row) => (
              <Badge tone={row.running ? 'active' : JOB[row.state][0]}>
                {row.running ? 'läuft' : JOB[row.state][1]}
              </Badge>
            ),
          },
          {
            title: 'Letzter Erfolg',
            cell: (row) => (row.last_success_at ? at(row.last_success_at) : 'nie'),
          },
          { title: 'Abstand', cell: (row) => duration(row.interval_seconds) },
          { title: 'Nächster Lauf', cell: (row) => (row.next_due_at ? at(row.next_due_at) : '–') },
          {
            title: 'Aktion',
            cell: (row) => (
              <button
                type="button"
                disabled={busy || !allowed || !source.importable || row.running}
                onClick={() => {
                  act('sync', { job: row.job }, `${row.label}: Abruf eingeplant.`)
                }}
              >
                Jetzt abrufen
              </button>
            ),
          },
        ]}
      />
      {feedback}
      {source.gap_count > 0 && (
        <details>
          <summary>{count(source.gap_count)} offene Lücken in den letzten Messreihen</summary>
          <ul>
            {source.gaps.map((gap) => (
              <li key={gap.station + gap.start}>
                {gap.station}: {at(gap.start)} bis {at(gap.end)}
              </li>
            ))}
          </ul>
        </details>
      )}
      <div className="cc-actions">
        <button
          type="button"
          onClick={() => {
            setShown(!shown)
          }}
        >
          {shown ? 'Importprotokoll ausblenden' : 'Importprotokoll zeigen'}
        </button>
        {!source.is_demo && (
          <ConfirmButton
            label={source.enabled ? 'Abruf ausschalten' : 'Abruf einschalten'}
            title={source.enabled ? 'Abruf ausschalten?' : 'Abruf einschalten?'}
            disabled={busy || !allowed}
            onConfirm={() => {
              act('enable', { enabled: !source.enabled }, 'Gespeichert.')
            }}
          >
            <p>
              {source.enabled
                ? 'Die Dashboards zeigen dann zunehmend veraltete Werte. Vorhandene Daten bleiben erhalten.'
                : 'Die regelmäßigen Abrufe bei der Quelle beginnen wieder.'}
            </p>
          </ConfirmButton>
        )}
        {source.documentation_url && (
          <a className="cc-button" href={source.documentation_url} target="_blank" rel="noreferrer">
            Dokumentation der Quelle
          </a>
        )}
      </div>
      {shown && <Imports slug={source.slug} />}
    </Panel>
  )
}

function Imports({ slug }: { slug: string }) {
  const resource = useResource<{ results: ImportRun[] }>(`sources/${slug}/runs/`, 10_000)
  return (
    <Loaded resource={resource}>
      {({ results }) => (
        <Table
          rows={results}
          rowKey={(row) => row.id}
          empty="Keine Importe protokolliert."
          columns={[
            { title: 'Beginn', cell: (row) => `${at(row.started_at)} (${ago(row.started_at)})` },
            { title: 'Aufgabe', cell: (row) => row.job_label },
            {
              title: 'Ergebnis',
              cell: (row) => <Badge tone={RESULT[row.status]}>{row.status_label}</Badge>,
            },
            { title: 'Dauer', cell: (row) => duration(row.duration_seconds) },
            {
              title: 'Umfang',
              cell: (row) =>
                Object.entries(row.counts)
                  .map(([key, value]) => `${key}: ${count(value)}`)
                  .join(', ') || '–',
            },
            {
              title: 'Fehler',
              cell: (row) =>
                row.error_count === 0 ? (
                  'keine'
                ) : (
                  <details>
                    <summary>{count(row.error_count)}</summary>
                    <ul>
                      {row.errors.map((item, index) => (
                        <li key={index}>
                          {item.subject} {item.message}
                        </li>
                      ))}
                    </ul>
                  </details>
                ),
            },
          ]}
        />
      )}
    </Loaded>
  )
}
