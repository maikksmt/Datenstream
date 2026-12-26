import { useState } from 'react'
import { call } from '../api'
import type { Grant, ProfileSummary } from '../api'
import { useSession } from '../context'
import { navigate } from '../router'
import { ConfirmButton, Field, Loaded, Panel, useAction } from '../ui'
import { useResource } from '../useResource'

export function AccessTab({
  profile,
  set,
}: {
  profile: ProfileSummary
  set: (profile: ProfileSummary) => void
}) {
  const { session } = useSession()
  const { run, busy, feedback } = useAction()
  const [name, setName] = useState(profile.name)
  const [description, setDescription] = useState(profile.description)
  const admin = session.user?.role === 'Administrator'
  const disabled = busy || !profile.allowed.configure
  const path = `profiles/${profile.id}/`
  const patch = (body: object, text: string) => {
    void run(async () => {
      set(await call<ProfileSummary>('PATCH', path, body))
    }, text)
  }
  return (
    <>
      {feedback}
      <Panel title="Profil">
        <form
          onSubmit={(event) => {
            event.preventDefault()
            patch({ name, description }, 'Gespeichert.')
          }}
        >
          <Field label="Name">
            <input
              value={name}
              maxLength={100}
              required
              disabled={disabled}
              onChange={(event) => {
                setName(event.target.value)
              }}
            />
          </Field>
          <Field label="Beschreibung">
            <input
              value={description}
              maxLength={300}
              disabled={disabled}
              onChange={(event) => {
                setDescription(event.target.value)
              }}
            />
          </Field>
          <button className="primary" disabled={disabled}>
            Speichern
          </button>
        </form>
        <div className="cc-actions">
          <button
            type="button"
            disabled={disabled || profile.archived}
            onClick={() => {
              patch(
                { enabled: !profile.enabled },
                profile.enabled ? 'Profil deaktiviert.' : 'Profil aktiviert.',
              )
            }}
          >
            {profile.enabled ? 'Deaktivieren' : 'Aktivieren'}
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              void run(async () => {
                const suffix = String(Date.now()).slice(-5)
                const copy = await call<ProfileSummary>('POST', `${path}duplicate/`, {
                  name: `${profile.name} (Kopie)`.slice(0, 100),
                  slug: `${profile.slug.slice(0, 38)}-kopie-${suffix}`,
                })
                navigate(`/control/profiles/${copy.id}/access/`)
              })
            }}
          >
            Duplizieren
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              void run(async () => {
                const content = await call<object>('GET', `${path}export/`)
                const url = URL.createObjectURL(
                  new Blob([JSON.stringify(content, null, 2)], { type: 'application/json' }),
                )
                const link = document.createElement('a')
                link.href = url
                link.download = `${profile.slug}.json`
                link.click()
                URL.revokeObjectURL(url)
              })
            }}
          >
            Exportieren
          </button>
          <ConfirmButton
            label={profile.archived ? 'Aus dem Archiv holen' : 'Archivieren'}
            title={profile.archived ? 'Profil zurückholen?' : 'Profil archivieren?'}
            disabled={disabled}
            onConfirm={() => {
              void run(async () => {
                set(
                  await call<ProfileSummary>('POST', `${path}archive/`, {
                    archived: !profile.archived,
                  }),
                )
              }, 'Gespeichert.')
            }}
          >
            <p>
              {profile.archived
                ? 'Das Profil erscheint wieder unter Streams. Zeitpläne müssen neu freigegeben werden.'
                : 'Das Profil verschwindet aus der Liste, seine Zeitpläne verlieren die Freigabe. Versionen und Sitzungen bleiben erhalten.'}
            </p>
          </ConfirmButton>
        </div>
      </Panel>
      {admin && <Grants profile={profile} set={set} />}
    </>
  )
}

const RIGHTS = [
  ['configure', 'Konfigurieren'],
  ['operate', 'Lokal testen'],
  ['broadcast', 'Senden'],
] as const

function Grants({
  profile,
  set,
}: {
  profile: ProfileSummary
  set: (profile: ProfileSummary) => void
}) {
  const path = `profiles/${profile.id}/grants/`
  const grants = useResource<{ grants: Grant[] }>(path)
  const { run, busy, feedback } = useAction()
  const [username, setUsername] = useState('')
  const store = (rows: Grant[]) =>
    run(async () => {
      grants.set(await call('PUT', path, { grants: rows }))
    }, 'Freigaben gespeichert.')
  return (
    <Panel title="Zugriff">
      <label className="cc-check">
        <input
          type="checkbox"
          checked={profile.restricted}
          disabled={busy}
          onChange={(event) => {
            const restricted = event.target.checked
            void run(async () => {
              set(await call<ProfileSummary>('PATCH', `profiles/${profile.id}/`, { restricted }))
            })
          }}
        />{' '}
        <span>
          Nur ausdrücklich freigegebene Konten
          <small>
            Sonst dürfen alle Operatoren diesen Stream bedienen. Eine Freigabe erweitert die Rolle
            eines Kontos nicht.
          </small>
        </span>
      </label>
      <Loaded resource={grants}>
        {(data) => (
          <>
            {data.grants.map((grant) => (
              <fieldset key={grant.username} className="cc-choice">
                <legend>{grant.username}</legend>
                {RIGHTS.map(([key, label]) => (
                  <label key={key}>
                    <input
                      type="checkbox"
                      checked={grant[key] ?? false}
                      disabled={busy}
                      onChange={(event) => {
                        const next = { ...grant, [key]: event.target.checked }
                        void store(data.grants.map((row) => (row === grant ? next : row)))
                      }}
                    />{' '}
                    {label}
                  </label>
                ))}
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    void store(data.grants.filter((row) => row !== grant))
                  }}
                >
                  Entfernen
                </button>
              </fieldset>
            ))}
            <form
              className="cc-inline"
              onSubmit={(event) => {
                event.preventDefault()
                void store([
                  ...data.grants,
                  { username, configure: false, operate: true, broadcast: false },
                ]).then((ok) => {
                  if (ok) setUsername('')
                })
              }}
            >
              <Field label="Konto hinzufügen">
                <input
                  value={username}
                  required
                  autoCapitalize="none"
                  onChange={(event) => {
                    setUsername(event.target.value)
                  }}
                />
              </Field>
              <button disabled={busy}>Hinzufügen</button>
            </form>
          </>
        )}
      </Loaded>
      {feedback}
    </Panel>
  )
}
