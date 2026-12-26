import { useState } from 'react'
import { call } from '../api'
import type { AuditEvent } from '../api'
import { at } from '../format'
import { Badge, Loaded, Table, useAction } from '../ui'
import type { Tone } from '../ui'
import { useResource } from '../useResource'
import { Changes } from './ConfigTab'

interface Page {
  results: AuditEvent[]
  next_before: number | null
}
const TONES: Record<AuditEvent['result'], Tone> = { ok: 'ok', rejected: 'warn', failed: 'bad' }

const title = (action: string) => {
  const text = action.replace(/_/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function AuditPage() {
  const first = useResource<Page>('audit/')
  const [older, setOlder] = useState<Page[]>([])
  const { run, busy, feedback } = useAction()
  return (
    <>
      <h1>Protokoll</h1>
      <p className="cc-soft">Wer hat wann was ausgelöst, einschließlich abgelehnter Versuche.</p>
      <Loaded resource={first}>
        {(page) => {
          const next = (older.at(-1) ?? page).next_before
          return (
            <>
              <Table
                rows={[page, ...older].flatMap((item) => item.results)}
                rowKey={(row) => row.id}
                empty="Keine Einträge."
                columns={[
                  { title: 'Zeit', cell: (row) => at(row.at) },
                  { title: 'Konto', cell: (row) => row.username || 'System' },
                  { title: 'Aktion', cell: (row) => title(row.action) },
                  { title: 'Gegenstand', cell: (row) => row.object_label || '–' },
                  {
                    title: 'Ergebnis',
                    cell: (row) => <Badge tone={TONES[row.result]}>{row.result_label}</Badge>,
                  },
                  {
                    title: 'Angaben',
                    cell: (row) =>
                      Object.keys(row.changes).length > 0 ? (
                        <Changes changes={row.changes} />
                      ) : (
                        row.detail || '–'
                      ),
                  },
                ]}
              />
              {next !== null && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    void run(async () => {
                      const more = await call<Page>('GET', `audit/?before=${String(next)}`)
                      setOlder((old) => [...old, more])
                    })
                  }}
                >
                  Ältere Einträge
                </button>
              )}
            </>
          )
        }}
      </Loaded>
      {feedback}
    </>
  )
}
