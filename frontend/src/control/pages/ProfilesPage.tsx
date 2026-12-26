import { useState } from 'react'
import { call } from '../api'
import type { Options, ProfileSummary } from '../api'
import { useSession } from '../context'
import { navigate } from '../router'
import { Field, Link, Loaded, Panel, useAction } from '../ui'
import { useResource } from '../useResource'
import { ProfileCard } from './OverviewPage'

const slugOf = (name: string) =>
  name
    .toLowerCase()
    .replace(/ä/g, 'ae')
    .replace(/ö/g, 'oe')
    .replace(/ü/g, 'ue')
    .replace(/ß/g, 'ss')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 50)

export function ProfilesPage() {
  const { can } = useSession()
  const [archived, setArchived] = useState(false)
  const resource = useResource<{ results: ProfileSummary[] }>(
    archived ? 'profiles/?archived=true' : 'profiles/',
    8000,
  )
  return (
    <>
      <h1>Streams</h1>
      <p className="cc-actions">
        <label className="cc-check">
          <input
            type="checkbox"
            checked={archived}
            onChange={(event) => {
              setArchived(event.target.checked)
            }}
          />{' '}
          Archiv zeigen
        </label>
        <Link href="/control/defaults/">Globale Standardwerte</Link>
      </p>
      <Loaded resource={resource}>
        {({ results }) => (
          <div className="cc-cards">
            {results.map((profile) => (
              <ProfileCard key={profile.id} profile={profile} reload={resource.reload} />
            ))}
            {results.length === 0 && <p className="cc-empty">Keine Profile vorhanden.</p>}
          </div>
        )}
      </Loaded>
      {can('configure') && <CreateProfile />}
    </>
  )
}

function CreateProfile() {
  const options = useResource<Options>('options/')
  const { run, busy, feedback } = useAction()
  const [name, setName] = useState('')
  const [module, setModule] = useState('')
  const open = (created: ProfileSummary) => {
    navigate(`/control/profiles/${created.id}/config/`)
  }
  return (
    <Panel title="Neuer Stream">
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(async () => {
            open(
              await call<ProfileSummary>('POST', 'profiles/', {
                name,
                slug: slugOf(name),
                module: module || options.data?.modules[0]?.key,
              }),
            )
          })
        }}
      >
        <Field label="Name" hint={name && `Kennung: ${slugOf(name)}`}>
          <input
            value={name}
            maxLength={100}
            required
            onChange={(event) => {
              setName(event.target.value)
            }}
          />
        </Field>
        <Field label="Fachmodul">
          <select
            value={module}
            onChange={(event) => {
              setModule(event.target.value)
            }}
          >
            {options.data?.modules.map((item) => (
              <option key={item.key} value={item.key}>
                {item.title}
              </option>
            ))}
          </select>
        </Field>
        <div className="cc-actions">
          <button className="primary" disabled={busy}>
            Anlegen
          </button>
          <label className="cc-button">
            Aus Datei importieren
            <input
              type="file"
              accept="application/json"
              className="cc-file"
              onChange={(event) => {
                const file = event.target.files?.[0]
                event.target.value = ''
                if (!file) return
                void run(async () => {
                  let content: unknown
                  try {
                    content = JSON.parse(await file.text())
                  } catch {
                    throw new Error('Die Datei enthält kein gültiges JSON.')
                  }
                  open(await call<ProfileSummary>('POST', 'profiles/import/', content))
                })
              }}
            />
          </label>
        </div>
      </form>
      {feedback}
    </Panel>
  )
}
