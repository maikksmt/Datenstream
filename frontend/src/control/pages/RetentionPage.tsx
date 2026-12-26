import { useState } from 'react'
import { call } from '../api'
import type { PolicyValues, Retention, RetentionRun } from '../api'
import { useSession } from '../context'
import { at, bytes, count, date } from '../format'
import { Badge, ConfirmButton, Facts, Field, Loaded, Notice, Panel, Table, useAction } from '../ui'
import type { Tone } from '../ui'
import { useResource } from '../useResource'

const FIELDS: [keyof PolicyValues, string, number, string][] = [
  ['raw_days', 'Messwerte in Originalauflösung', 35, 'danach bleiben Stunden- und Tageswerte'],
  ['hourly_days', 'Stundenwerte', 35, 'danach bleiben Tageswerte'],
  ['daily_days', 'Tageswerte', 35, ''],
  ['import_days', 'Importprotokolle', 7, ''],
  ['technical_days', 'Sitzungsprotokolle und Betriebsmesswerte', 1, ''],
  ['audit_days', 'Auditprotokoll', 30, ''],
  ['artifact_days', 'Aufnahmen lokaler Tests', 1, 'gilt auch ohne aktivierte Löschung'],
]
const TONES: Record<RetentionRun['state'], Tone> = {
  running: 'active',
  succeeded: 'ok',
  partial: 'warn',
  failed: 'bad',
}

interface ReportItem {
  label: string
  rows: number
  oldest: string | null
  newest: string | null
  estimated_bytes: number | null
}
interface Report {
  items?: Record<string, ReportItem>
  total_rows?: number
  estimated_bytes?: number | null
  days_to_condense?: number
  condensed?: { days: number; measurements: number; remaining: number; failed: unknown[] }
  deleted?: Record<string, number>
  blocked_days?: string[]
}

const same = (a: Record<string, number>, b: Record<string, number>) =>
  Object.keys(a).every((key) => a[key] === b[key])

export function RetentionPage() {
  const resource = useResource<Retention>('retention/', 15_000)
  const [saved, setSaved] = useState(false)
  return (
    <>
      <h1>Aufbewahrung</h1>
      <Loaded resource={resource}>
        {(data) => (
          <>
            {saved && <Notice tone="ok">Fristen gespeichert.</Notice>}
            <Content
              key={data.version}
              data={data}
              set={resource.set}
              reload={resource.reload}
              onSaved={setSaved}
            />
          </>
        )}
      </Loaded>
    </>
  )
}

function Content({
  data,
  set,
  reload,
  onSaved,
}: {
  data: Retention
  set: (data: Retention) => void
  reload: () => void
  onSaved: (saved: boolean) => void
}) {
  const { can } = useSession()
  const { run, busy, feedback } = useAction()
  const [values, setValues] = useState<PolicyValues>(data.values)
  const [backup, setBackup] = useState(false)
  const allowed = can('retention')
  const changed = !same(values, data.values)
  const trial = data.runs.find((item) => item.kind === 'dry_run' && item.state === 'succeeded')
  const current = trial && same(trial.policy, data.values)
  return (
    <>
      <Panel
        title="Löschung"
        aside={
          <Badge tone={data.active ? 'ok' : 'idle'}>
            {data.active ? 'aktiviert' : 'nicht aktiviert'}
          </Badge>
        }
      >
        <p>
          {data.active
            ? `Aktiviert von ${data.activated_by ?? '–'} am ${at(data.activated_at)}. Nächster Lauf: ${at(data.next_run_at)}.`
            : 'Es wird nichts gelöscht, außer abgelaufenen Testaufnahmen. Messwerte werden bereits verdichtet.'}
        </p>
        <Facts
          items={[
            ['Verdichtete Tage', count(data.condensed.days)],
            ['Zeitraum', `${date(data.condensed.oldest)} bis ${date(data.condensed.newest)}`],
            ['Noch zu verdichten', count(data.condensed.open_days)],
            ['Fehlgeschlagen', count(data.condensed.failed_days)],
            ['Originalwerte gelöscht', `${count(data.condensed.deleted_days)} Tage`],
          ]}
        />
        {data.active && allowed && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              void run(async () => {
                set(await call<Retention>('POST', 'retention/deactivate/'))
              }, 'Löschung ausgeschaltet.')
            }}
          >
            Löschung ausschalten
          </button>
        )}
      </Panel>

      <Panel title="1. Fristen in Tagen">
        <form
          onSubmit={(event) => {
            event.preventDefault()
            onSaved(false)
            void run(async () => {
              set(
                await call<Retention>('PUT', 'retention/', {
                  ...values,
                  expected_version: data.version,
                }),
              )
            }).then(onSaved)
          }}
        >
          <div className="cc-grid">
            {FIELDS.map(([key, label, min, hint]) => (
              <Field key={key} label={label} hint={hint}>
                <input
                  type="number"
                  min={min}
                  max={36500}
                  required
                  disabled={!allowed || busy}
                  value={Number.isNaN(values[key]) ? '' : values[key]}
                  onChange={(event) => {
                    setValues({ ...values, [key]: event.target.valueAsNumber })
                  }}
                />
              </Field>
            ))}
          </div>
          {data.active && changed && (
            <Notice tone="warn">
              Kürzere Fristen schalten die Löschung aus, bis ein neuer Probelauf bestätigt ist.
            </Notice>
          )}
          <div className="cc-actions">
            <button className="primary" disabled={!allowed || busy || !changed}>
              Speichern
            </button>
            <button
              type="button"
              disabled={!allowed || busy}
              onClick={() => {
                setValues(data.defaults)
              }}
            >
              Vorgaben einsetzen
            </button>
          </div>
        </form>
      </Panel>

      <Panel title="2. Probelauf">
        <p>Zählt, was gelöscht würde. Es wird nichts verändert.</p>
        <button
          type="button"
          disabled={!allowed || busy || changed}
          onClick={() => {
            void run(() => call('POST', 'retention/dry-run/', {}), 'Probelauf beendet.').then(
              reload,
            )
          }}
        >
          Probelauf starten
        </button>
        {trial && <TrialReport run={trial} />}
        {trial && !current && (
          <Notice tone="warn">
            Dieser Probelauf gehört zu anderen Fristen. Bitte neu starten.
          </Notice>
        )}
      </Panel>

      {!data.active && (
        <Panel title="3. Aktivieren">
          <label className="cc-check">
            <input
              type="checkbox"
              checked={backup}
              disabled={!allowed || busy}
              onChange={(event) => {
                setBackup(event.target.checked)
              }}
            />{' '}
            Eine aktuelle Sicherung liegt vor und ihre Wiederherstellung wurde geprüft.
          </label>
          <ConfirmButton
            label="Löschung aktivieren"
            title="Automatische Löschung aktivieren?"
            className="danger"
            disabled={!allowed || busy || !current || !backup || changed}
            onConfirm={() => {
              void run(async () => {
                set(
                  await call<Retention>('POST', 'retention/activate/', {
                    dry_run_id: trial?.id,
                    backup_confirmed: backup,
                  }),
                )
              }, 'Löschung aktiviert.')
            }}
          >
            <p>
              Ab dem nächsten Lauf ({at(data.next_run_at)}) werden abgelaufene Daten täglich
              endgültig gelöscht, zunächst etwa{' '}
              <strong>{count(trial?.report.total_rows as number)}</strong> Zeilen. Originalmesswerte
              lassen sich danach nur aus einer Sicherung zurückholen.
            </p>
          </ConfirmButton>
          {!current && (
            <p className="cc-soft">Zuerst ist ein Probelauf mit den gespeicherten Fristen nötig.</p>
          )}
        </Panel>
      )}
      {feedback}

      <Panel title="Letzte Läufe">
        <Table
          rows={data.runs}
          rowKey={(row) => row.id}
          empty="Noch kein Lauf."
          columns={[
            { title: 'Beginn', cell: (row) => at(row.started_at) },
            { title: 'Art', cell: (row) => row.kind_label },
            {
              title: 'Ergebnis',
              cell: (row) => <Badge tone={TONES[row.state]}>{row.state_label}</Badge>,
            },
            { title: 'Umfang', cell: (row) => summary(row) },
          ]}
        />
      </Panel>
    </>
  )
}

function summary(run: RetentionRun): string {
  if (run.error) return run.error
  const report = run.report as Report
  const parts: string[] = []
  if (report.total_rows !== undefined) parts.push(`${count(report.total_rows)} Zeilen betroffen`)
  if (report.condensed) parts.push(`${count(report.condensed.days)} Tage verdichtet`)
  if (report.deleted) {
    const total = Object.values(report.deleted).reduce((sum, value) => sum + value, 0)
    parts.push(`${count(total)} Zeilen gelöscht`)
  }
  if (report.blocked_days?.length) {
    parts.push(`${count(report.blocked_days.length)} Tage wegen Fehlern zurückgehalten`)
  }
  return parts.join(', ') || '–'
}

function TrialReport({ run }: { run: RetentionRun }) {
  const report = run.report as Report
  return (
    <>
      <p>
        Stand {at(run.started_at)}: <strong>{count(report.total_rows)}</strong> Zeilen, etwa{' '}
        {bytes(report.estimated_bytes)}. Der Platz wird innerhalb der Datenbank wieder frei, die
        Dateien schrumpfen dadurch nicht sofort.
      </p>
      <Table
        rows={Object.values(report.items ?? {})}
        rowKey={(row) => row.label}
        empty="Nichts betroffen."
        columns={[
          { title: 'Bereich', cell: (row) => row.label },
          { title: 'Zeilen', cell: (row) => count(row.rows) },
          {
            title: 'Zeitraum',
            cell: (row) => (row.oldest ? `${date(row.oldest)} bis ${date(row.newest)}` : '–'),
          },
          {
            title: 'Größe',
            cell: (row) => (row.estimated_bytes ? `etwa ${bytes(row.estimated_bytes)}` : '–'),
          },
        ]}
      />
    </>
  )
}
