import { useState } from 'react'
import { call } from '../api'
import type { Configuration, ProfileSummary, Revision } from '../api'
import { ConfigForm } from '../ConfigForm'
import { at, plain } from '../format'
import { ConfirmButton, Loaded, Panel, Table, useAction } from '../ui'
import { useResource } from '../useResource'
import { PreviewFrame } from './ProfilePage'

export function ConfigTab({ profile, reload }: { profile: ProfileSummary; reload: () => void }) {
  const path = `profiles/${profile.id}/configuration/`
  const configuration = useResource<Configuration>(path)
  const [saved, setSaved] = useState('')
  const apply = (next: Configuration) => {
    configuration.set(next)
    const waiting = Object.values(next.pending_effects)
    setSaved(
      `Als Version ${String(next.revision)} gespeichert. ` +
        (!profile.run
          ? 'Gilt ab dem nächsten Start.'
          : waiting.length === 0
            ? 'Die laufende Sitzung übernimmt die Änderung.'
            : 'Ein Teil wirkt erst nach Encoder-Neustart oder mit der nächsten Sendung.'),
    )
    reload()
  }
  return (
    <>
      <Panel title="Vorschau der gespeicherten Konfiguration">
        <PreviewFrame id={profile.id} name={profile.name} revision={profile.revision} />
      </Panel>
      <Loaded resource={configuration}>
        {(data) => (
          <ConfigForm
            key={data.revision}
            configuration={data}
            withModule
            readOnly={!profile.allowed.configure}
            saved={saved}
            onSave={async (body) => {
              apply(await call<Configuration>('PUT', path, body))
            }}
          />
        )}
      </Loaded>
      <Revisions profile={profile} onRestore={apply} />
    </>
  )
}

function Revisions({
  profile,
  onRestore,
}: {
  profile: ProfileSummary
  onRestore: (next: Configuration) => void
}) {
  const revisions = useResource<{ results: Revision[] }>(
    `profiles/${profile.id}/revisions/?stand=${String(profile.revision)}`,
  )
  const { run, busy, feedback } = useAction()
  return (
    <Panel title="Versionen">
      {feedback}
      <Loaded resource={revisions}>
        {({ results }) => (
          <Table
            rows={results}
            rowKey={(row) => row.number}
            empty="Keine Versionen."
            columns={[
              { title: 'Version', cell: (row) => row.number },
              { title: 'Gespeichert', cell: (row) => at(row.created_at) },
              { title: 'Von', cell: (row) => row.created_by ?? 'System' },
              { title: 'Notiz', cell: (row) => row.note || '–' },
              { title: 'Änderungen', cell: (row) => <Changes changes={row.changes} /> },
              {
                title: 'Aktion',
                cell: (row) =>
                  row.number === profile.revision ? (
                    'aktuell'
                  ) : (
                    <ConfirmButton
                      label="Zurückholen"
                      title={`Version ${String(row.number)} zurückholen?`}
                      disabled={busy || !profile.allowed.configure}
                      onConfirm={() => {
                        void run(async () => {
                          onRestore(
                            await call<Configuration>(
                              'POST',
                              `profiles/${profile.id}/revisions/${String(row.number)}/restore/`,
                            ),
                          )
                        })
                      }}
                    >
                      <p>
                        Der alte Stand wird als neue Version gespeichert. Bereits ausgeführte
                        Aktionen auf YouTube werden dadurch nicht rückgängig.
                      </p>
                    </ConfirmButton>
                  ),
              },
            ]}
          />
        )}
      </Loaded>
    </Panel>
  )
}

export function Changes({ changes }: { changes: Record<string, unknown> }) {
  const rows = Object.entries(changes)
  if (rows.length === 0) return '–'
  return (
    <ul className="cc-changes">
      {rows.map(([key, value]) => {
        const pair = value as { alt?: unknown; neu?: unknown } | null
        const isPair = pair !== null && typeof pair === 'object' && 'neu' in pair
        return (
          <li key={key}>
            <code>{key}</code>: {isPair ? `${plain(pair.alt)} → ${plain(pair.neu)}` : plain(value)}
          </li>
        )
      })}
    </ul>
  )
}
