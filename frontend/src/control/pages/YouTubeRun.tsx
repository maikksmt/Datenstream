import { useState } from 'react'
import { call } from '../api'
import type { Options, ProfileSummary, Upcoming, YouTubeState } from '../api'
import { ago, at, count } from '../format'
import { EXTERNAL, LIFE_CYCLE, PRIVACY } from '../status'
import { Badge, ConfirmButton, Facts, Field, Link, Notice, Panel, useAction } from '../ui'
import { useResource } from '../useResource'

const HEALTH: Record<string, string> = {
  good: 'gut',
  ok: 'ausreichend',
  bad: 'schlecht',
  noData: 'keine Daten',
}
const STREAM: Record<string, string> = {
  created: 'angelegt',
  ready: 'bereit, kein Video',
  active: 'empfängt Video',
  inactive: 'kein Video',
  error: 'Fehler',
}

export function YouTubeRun({
  state,
  mayGoLive,
  busy,
  onGoLive,
  onMetadata,
}: {
  state: YouTubeState
  mayGoLive: boolean
  busy: boolean
  onGoLive: () => void
  onMetadata: () => void
}) {
  const live = state.life_cycle === 'live'
  const receiving = state.stream_status === 'active'
  return (
    <Panel
      title={state.test_provider ? 'YouTube (Simulator, kein echtes YouTube)' : 'YouTube'}
      aside={
        <Badge tone={live ? 'active' : state.external === 'unknown' ? 'bad' : 'warn'}>
          {LIFE_CYCLE[state.life_cycle ?? ''] ?? EXTERNAL[state.external]}
        </Badge>
      }
    >
      {state.error && <Notice tone="bad">{state.error}</Notice>}
      <Facts
        items={[
          ['Kanal', state.channel ?? '–'],
          [
            'Übertragungs-ID',
            state.broadcast_id ? (
              <code key="id" className="cc-wrap">
                {state.broadcast_id}
              </code>
            ) : (
              'noch keine'
            ),
          ],
          ['Sichtbarkeit', PRIVACY[state.privacy ?? ''] ?? 'noch unbekannt'],
          ['Videoeingang', STREAM[state.stream_status ?? ''] ?? 'noch unbekannt'],
          ['Qualität laut YouTube', HEALTH[state.health ?? ''] ?? 'noch unbekannt'],
          [
            'Zuschauer',
            state.viewers === null
              ? 'keine Angabe'
              : `${count(state.viewers)} (${ago(state.viewers_at)})`,
          ],
          ['Zuletzt geprüft', state.checked_at ? at(state.checked_at) : 'noch nicht'],
        ]}
      />
      {state.health_issues.length > 0 && (
        <ul>
          {state.health_issues.map((issue) => (
            <li key={issue.reason}>
              {issue.severity}: {issue.reason}
            </li>
          ))}
        </ul>
      )}
      <div className="cc-actions">
        {!live && (
          <ConfirmButton
            label={state.go_live_requested ? 'Live-Schaltung läuft …' : 'Live schalten'}
            title="Sendung live schalten?"
            className="primary"
            disabled={busy || !mayGoLive || !receiving || state.go_live_requested}
            onConfirm={onGoLive}
          >
            <p>
              Die Sendung ist danach für Zuschauer mit der Sichtbarkeit{' '}
              <strong>{PRIVACY[state.privacy ?? ''] ?? 'laut YouTube'}</strong> erreichbar.
            </p>
          </ConfirmButton>
        )}
        <ConfirmButton
          label="Gespeicherte Angaben übertragen"
          title="Angaben auf YouTube ändern?"
          disabled={busy || !mayGoLive || !state.broadcast_id}
          onConfirm={onMetadata}
        >
          <p>
            Titel, Beschreibung und Sichtbarkeit der laufenden Sendung werden mit den gespeicherten
            Angaben überschrieben.
          </p>
        </ConfirmButton>
        {state.watch_url && (
          <a className="cc-button" href={state.watch_url} target="_blank" rel="noreferrer">
            Auf YouTube ansehen
          </a>
        )}
        {state.studio_url && (
          <a className="cc-button" href={state.studio_url} target="_blank" rel="noreferrer">
            YouTube Studio
          </a>
        )}
      </div>
    </Panel>
  )
}

/** Kanal des Profils und optional eine bereits geplante Sendung. */
export function YouTubeTarget({
  profile,
  onChange,
}: {
  profile: ProfileSummary
  onChange: () => void
}) {
  const options = useResource<Options>('options/')
  const { run, busy, feedback } = useAction()
  const [upcoming, setUpcoming] = useState<{ assigned: string | null; results: Upcoming[] } | null>(
    null,
  )
  const path = `profiles/${profile.id}/youtube/broadcasts/`
  const targets = options.data?.targets.filter((item) => item.kind === 'youtube') ?? []
  if (options.data && targets.length === 0) {
    return (
      <Notice tone="warn">
        Noch kein YouTube-Kanal verbunden. <Link href="/control/youtube/">Kanal verbinden</Link>
      </Notice>
    )
  }
  return (
    <>
      <Field label="YouTube-Kanal">
        <select
          value={profile.target?.id ?? ''}
          disabled={busy || !profile.allowed.configure || !profile.allowed.broadcast}
          onChange={(event) => {
            const id = event.target.value
            void run(
              () => call('PATCH', `profiles/${profile.id}/`, { target_id: id ? Number(id) : null }),
              'Kanal gespeichert.',
            ).then(() => {
              setUpcoming(null)
              onChange()
            })
          }}
        >
          <option value="">keiner</option>
          {targets.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </Field>
      {profile.target &&
        profile.allowed.broadcast &&
        (upcoming ? (
          <Field
            label="Sendung"
            hint="Eine ausgewählte vorhandene Sendung wird einmal verwendet; danach gilt wieder „neu“."
          >
            <select
              value={upcoming.assigned ?? ''}
              disabled={busy}
              onChange={(event) => {
                const id = event.target.value || null
                void run(async () => {
                  setUpcoming(await call('POST', path, { broadcast_id: id }))
                }, 'Auswahl gespeichert.').then(onChange)
              }}
            >
              <option value="">neue Sendung anlegen</option>
              {upcoming.results.map((item) => (
                <option key={item.id} value={item.id} disabled={item.problem !== null}>
                  {item.problem && 'nicht wählbar, startet automatisch: '}
                  {item.title} ({PRIVACY[item.privacy ?? ''] ?? '–'}, {at(item.scheduled_start)})
                </option>
              ))}
            </select>
          </Field>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              void run(async () => {
                setUpcoming(await call('GET', path))
              })
            }}
          >
            Bereits geplante Sendung wählen
          </button>
        ))}
      {feedback}
    </>
  )
}
