import { useState } from 'react'
import { call, intentKey } from '../api'
import type { ProfileSummary, Readiness, RunDetail, RunKind } from '../api'
import { ago, at, bytes, count, duration, number } from '../format'
import { KIND, PRIVACY, profileTone, runTone } from '../status'
import {
  Badge,
  Checks,
  ConfirmButton,
  Facts,
  Link,
  Loaded,
  Notice,
  Panel,
  Table,
  useAction,
} from '../ui'
import { useResource } from '../useResource'
import { AccessTab } from './AccessTab'
import { ConfigTab } from './ConfigTab'
import { SchedulesTab } from './SchedulesTab'
import { YouTubeRun, YouTubeTarget } from './YouTubeRun'

const TABS = [
  ['', 'Steuerung'],
  ['config', 'Konfiguration'],
  ['schedules', 'Zeitplan'],
  ['runs', 'Sitzungen'],
  ['access', 'Verwaltung'],
] as const

export function ProfilePage({ id, tab }: { id: string; tab: string }) {
  const resource = useResource<ProfileSummary>(`profiles/${id}/`, 3000)
  return (
    <Loaded resource={resource}>
      {(profile) => (
        <>
          <p className="cc-soft">
            <Link href="/control/profiles/">Streams</Link>
          </p>
          <div className="cc-head">
            <h1>{profile.name}</h1>
            <Badge tone={profileTone(profile.status)}>{profile.status_label}</Badge>
          </div>
          <nav className="cc-tabs" aria-label="Bereiche des Streams">
            {TABS.map(([key, label]) => (
              <Link
                key={key}
                href={`/control/profiles/${id}/${key && `${key}/`}`}
                aria-current={tab === key ? 'page' : undefined}
              >
                {label}
              </Link>
            ))}
          </nav>
          {tab === '' && <ControlTab profile={profile} reload={resource.reload} />}
          {tab === 'config' && <ConfigTab profile={profile} reload={resource.reload} />}
          {tab === 'schedules' && <SchedulesTab profile={profile} />}
          {tab === 'runs' && <RunsTab profile={profile} />}
          {tab === 'access' && <AccessTab profile={profile} set={resource.set} />}
        </>
      )}
    </Loaded>
  )
}

const EFFECT_NAMES: Record<string, string> = {
  display: 'Darstellung',
  module: 'Daten und Karte',
  video: 'Video',
  recovery: 'Wiederanlauf',
  maintenance: 'Wartungsbild',
  limits: 'Laufzeit',
  broadcast: 'YouTube-Angaben',
}

function ControlTab({ profile, reload }: { profile: ProfileSummary; reload: () => void }) {
  const { run, busy, feedback } = useAction()
  const active = profile.run
  const act = (path: string, success: string, body: object = {}) => {
    const key = intentKey()
    void run(() => call('POST', `profiles/${profile.id}/${path}/`, { key, ...body }), success).then(
      reload,
    )
  }
  const { operate, broadcast } = profile.allowed
  const sending = active?.kind === 'broadcast'
  const mayStop = sending ? broadcast : operate
  const restart = Object.entries(profile.pending_effects).filter(
    ([, e]) => e === 'renderer_restart',
  )
  return (
    <>
      {feedback}
      {profile.pending_operation && (
        <Notice tone="warn">
          Auftrag läuft: {profile.pending_operation.detail || 'wird ausgeführt'}
        </Notice>
      )}
      {Object.keys(profile.pending_effects).length > 0 && (
        <Notice tone="warn">
          Gespeichert, aber in der laufenden Sitzung noch nicht wirksam:{' '}
          {Object.keys(profile.pending_effects)
            .map((name) => EFFECT_NAMES[name] ?? name)
            .join(', ')}
          .
          {restart.length > 0 && operate && (
            <ConfirmButton
              label="Encoder jetzt neu starten"
              title="Encoder neu starten?"
              disabled={busy}
              onConfirm={() => {
                act('restart', 'Encoder-Neustart angefordert.')
              }}
            >
              <p>Das Videobild ist dabei für einige Sekunden unterbrochen.</p>
            </ConfirmButton>
          )}
        </Notice>
      )}
      <div className="cc-split">
        <Preview profile={profile} />
        <Panel title={active ? KIND[active.kind] : 'Starten'}>
          {active ? (
            <>
              <LiveFacts id={active.id} />
              <div className="cc-actions">
                <ConfirmButton
                  label={active.state === 'stopping' ? 'Wird gestoppt …' : 'Stoppen'}
                  title={sending ? 'Sendung beenden?' : 'Lokalen Test beenden?'}
                  confirmLabel="Stoppen"
                  className="danger"
                  disabled={busy || !mayStop || active.state === 'stopping'}
                  onConfirm={() => {
                    act('stop', 'Stop angefordert. Der Status zeigt, wann er vollzogen ist.')
                  }}
                >
                  <p>
                    {sending
                      ? 'Die YouTube-Sendung wird endgültig abgeschlossen und kann nicht fortgesetzt werden.'
                      : 'Die Testaufnahme wird danach automatisch geprüft.'}
                  </p>
                </ConfirmButton>
                <LiveSwitches profile={profile} reload={reload} />
              </div>
            </>
          ) : (
            <StartArea profile={profile} busy={busy} act={act} reload={reload} />
          )}
        </Panel>
      </div>
      {active?.youtube && (
        <YouTubeRun
          state={active.youtube}
          mayGoLive={broadcast}
          busy={busy}
          onGoLive={() => {
            act('go-live', 'Live-Schaltung angefordert. Bestätigt ist sie erst mit Status „live“.')
          }}
          onMetadata={() => {
            void run(
              () => call('POST', `profiles/${profile.id}/youtube/metadata/`),
              'Titel, Beschreibung und Sichtbarkeit wurden übertragen.',
            ).then(reload)
          }}
        />
      )}
      {!active && profile.last_run && (
        <Panel
          title="Letzte Sitzung"
          aside={<Badge tone={runTone(profile.last_run)}>{profile.last_run.state_label}</Badge>}
        >
          <RunOutcome id={profile.last_run.id} />
          {profile.last_run.youtube?.external === 'unknown' && operate && (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                void run(
                  () => call('POST', `profiles/${profile.id}/youtube/recheck/`),
                  'Abgleich mit YouTube angefordert.',
                ).then(reload)
              }}
            >
              Zustand auf YouTube erneut abgleichen
            </button>
          )}
        </Panel>
      )}
    </>
  )
}

function StartArea({
  profile,
  busy,
  act,
  reload,
}: {
  profile: ProfileSummary
  reload: () => void
  busy: boolean
  act: (path: string, success: string, body?: object) => void
}) {
  const [kind, setKind] = useState<RunKind>('local_test')
  const readiness = useResource<Readiness>(`profiles/${profile.id}/readiness/?kind=${kind}`, 10_000)
  const allowed = kind === 'broadcast' ? profile.allowed.broadcast : profile.allowed.operate
  const privacy = useResource<{ effective: { broadcast?: { privacy?: string } } }>(
    kind === 'broadcast' ? `profiles/${profile.id}/configuration/` : null,
  )
  const visibility = PRIVACY[privacy.data?.effective.broadcast?.privacy ?? '']
  return (
    <>
      <fieldset className="cc-choice">
        <legend>Art</legend>
        {(['local_test', 'broadcast'] as const).map((value) => (
          <label key={value}>
            <input
              type="radio"
              name="kind"
              checked={kind === value}
              onChange={() => {
                setKind(value)
              }}
            />{' '}
            {KIND[value]}
          </label>
        ))}
      </fieldset>
      <p className="cc-soft">
        {kind === 'local_test'
          ? 'Sendet nur an das Testziel auf diesem Server. Nichts verlässt das System.'
          : 'Legt eine echte Sendung auf YouTube an. Live geht sie erst nach der Live-Schaltung.'}
      </p>
      {kind === 'broadcast' && (
        <YouTubeTarget
          profile={profile}
          onChange={() => {
            readiness.reload()
            reload()
          }}
        />
      )}
      <Loaded resource={readiness}>
        {(data) => (
          <>
            <Checks items={data.checks} />
            {kind === 'local_test' ? (
              <button
                type="button"
                className="primary"
                disabled={busy || !data.startable || !allowed}
                onClick={() => {
                  act('start', 'Lokaler Test angefordert.', { kind })
                }}
              >
                Lokalen Test starten
              </button>
            ) : (
              <ConfirmButton
                label="Sendung starten"
                title="YouTube-Sendung starten?"
                className="primary"
                disabled={busy || !data.startable || !allowed || !visibility}
                onConfirm={() => {
                  act('start', 'Sendung angefordert. YouTube bestätigt jeden Schritt einzeln.', {
                    kind,
                  })
                }}
              >
                <p>
                  Auf dem verbundenen Kanal wird eine Sendung mit der Sichtbarkeit{' '}
                  <strong>{visibility}</strong> angelegt und Video an YouTube gesendet.
                </p>
              </ConfirmButton>
            )}
            {!allowed && <p className="cc-soft">Ihrem Konto fehlt dafür die Freigabe.</p>}
          </>
        )}
      </Loaded>
    </>
  )
}

function LiveSwitches({ profile, reload }: { profile: ProfileSummary; reload: () => void }) {
  const { run, busy, feedback } = useAction()
  const change = (body: object) => {
    void run(() => call('PATCH', `profiles/${profile.id}/live/`, body)).then(reload)
  }
  const disabled = busy || !profile.allowed.operate
  return (
    <>
      <button
        type="button"
        aria-pressed={profile.maintenance}
        disabled={disabled}
        onClick={() => {
          change({ maintenance: !profile.maintenance })
        }}
      >
        {profile.maintenance ? 'Wartungsbild beenden' : 'Wartungsbild zeigen'}
      </button>
      <button
        type="button"
        aria-pressed={profile.rotation_paused}
        disabled={disabled}
        onClick={() => {
          change({ rotation_paused: !profile.rotation_paused })
        }}
      >
        {profile.rotation_paused ? 'Stationswechsel fortsetzen' : 'Stationswechsel anhalten'}
      </button>
      {feedback}
    </>
  )
}

function LiveFacts({ id }: { id: string }) {
  const detail = useResource<RunDetail>(`runs/${id}/`, 3000)
  return (
    <Loaded resource={detail}>
      {(run) => (
        <>
          <Facts
            items={[
              [
                'Zustand',
                <Badge key="s" tone={runTone(run)}>
                  {run.state_label}
                </Badge>,
              ],
              ['Läuft seit', run.started_at ? at(run.started_at) : 'startet noch'],
              ['Endet spätestens', run.ends_at ? at(run.ends_at) : 'ohne Zeitlimit'],
              ['Bildrate', number(run.metrics.fps, 'Bilder/s')],
              ['Tempo', number(run.metrics.speed, '× Echtzeit')],
              ['Verlorene Bilder', count(run.metrics.dropped_frames)],
              ['Zielbitrate', number(run.metrics.bitrate_kbps, 'kbit/s')],
              ['CPU der Sitzung', number(run.metrics.cpu_percent, '% eines Kerns')],
              ['Speicher', bytes(run.metrics.memory_bytes)],
              ['Encoder-Neustarts', count(run.encoder_restarts)],
              ['Konfiguration', `Version ${String(run.applied_revision)}`],
            ]}
          />
          <Events run={run} />
        </>
      )}
    </Loaded>
  )
}

function Events({ run }: { run: RunDetail }) {
  return (
    <details className="cc-events">
      <summary>Verlauf ({run.events.length})</summary>
      <ol>
        {run.events.map((item, index) => (
          <li key={`${item.at}${String(index)}`} className={item.level}>
            <time dateTime={item.at}>{at(item.at)}</time> {item.message}
          </li>
        ))}
      </ol>
    </details>
  )
}

interface Probe {
  ok?: boolean
  problem?: string
  width?: number
  height?: number
  average_fps?: number
  average_kbps?: number
  duration_seconds?: number
}

export function RunOutcome({ id }: { id: string }) {
  const detail = useResource<RunDetail>(`runs/${id}/`)
  return (
    <Loaded resource={detail}>
      {(run) => {
        const probe = run.probe as Probe | null
        const seconds =
          run.started_at && run.ended_at
            ? (Date.parse(run.ended_at) - Date.parse(run.started_at)) / 1000
            : null
        return (
          <>
            {run.error && <p className="cc-error">{run.error}</p>}
            <Facts
              items={[
                ['Art', KIND[run.kind]],
                ['Dauer', duration(seconds)],
                ['Beendet', run.ended_at ? `${at(run.ended_at)} (${ago(run.ended_at)})` : '–'],
                ['Grund', run.end_reason || '–'],
                [
                  'Prüfung der Aufnahme',
                  probe ? (
                    <Badge key="p" tone={probe.ok ? 'ok' : 'bad'}>
                      {probe.ok ? 'Bild und Ton in Ordnung' : (probe.problem ?? 'fehlgeschlagen')}
                    </Badge>
                  ) : (
                    'keine Aufnahme'
                  ),
                ],
                ...(probe?.width
                  ? ([
                      [
                        'Empfangen',
                        `${String(probe.width)} × ${String(probe.height)}, ${number(probe.average_fps, 'Bilder/s')}, ${number(probe.average_kbps, 'kbit/s')}`,
                      ],
                    ] as [string, string][])
                  : []),
              ]}
            />
            <Events run={run} />
          </>
        )
      }}
    </Loaded>
  )
}

/** Zeigt laufend das gesendete Bild, sonst die Anzeige mit gespeicherter Konfiguration. */
export function Preview({ profile }: { profile: ProfileSummary }) {
  const running = profile.run?.state === 'running'
  const [interactive, setInteractive] = useState(false)
  const showImage = running && !interactive
  return (
    <Panel
      title={showImage ? 'Gesendetes Bild' : 'Vorschau der gespeicherten Konfiguration'}
      aside={
        running && (
          <button
            type="button"
            onClick={() => {
              setInteractive(!interactive)
            }}
          >
            {interactive ? 'Gesendetes Bild' : 'Vorschau'}
          </button>
        )
      }
    >
      {showImage && profile.run ? (
        <SentImage id={profile.run.id} beat={profile.run.metrics.frames ?? 0} />
      ) : (
        <PreviewFrame id={profile.id} name={profile.name} revision={profile.revision} />
      )}
    </Panel>
  )
}

function SentImage({ id, beat }: { id: string; beat: number }) {
  const [failed, setFailed] = useState(false)
  return (
    <>
      <img
        className="cc-screen"
        src={`/api/control/runs/${id}/image/?t=${String(beat)}`}
        alt="Standbild des laufenden Streams"
        hidden={failed}
        onLoad={() => {
          setFailed(false)
        }}
        onError={() => {
          setFailed(true)
        }}
      />
      {failed && <p className="cc-empty">Noch kein Standbild vorhanden.</p>}
      <small className="cc-soft">Standbild, etwa alle fünf Sekunden neu.</small>
    </>
  )
}

export function PreviewFrame({
  id,
  name,
  revision,
}: {
  id: string
  name: string
  revision: number
}) {
  const [width, setWidth] = useState(0)
  return (
    <div
      className="cc-screen"
      ref={(node) => {
        if (!node) return
        const observer = new ResizeObserver(() => {
          setWidth(node.clientWidth)
        })
        observer.observe(node)
        return () => {
          observer.disconnect()
        }
      }}
    >
      {width > 0 && (
        <iframe
          key={revision}
          title={`Vorschau ${name}`}
          src={`/stage/preview/${id}/`}
          style={{ transform: `scale(${String(width / 1920)})` }}
        />
      )}
    </div>
  )
}

function RunsTab({ profile }: { profile: ProfileSummary }) {
  const runs = useResource<{ results: RunDetail[] }>(`profiles/${profile.id}/runs/`, 10_000)
  const [selected, setSelected] = useState<string | null>(null)
  return (
    <>
      <Loaded resource={runs}>
        {({ results }) => (
          <Table
            rows={results}
            rowKey={(row) => row.id}
            empty="Es gab noch keine Sitzung."
            columns={[
              { title: 'Beginn', cell: (row) => at(row.created_at) },
              { title: 'Art', cell: (row) => KIND[row.kind] },
              {
                title: 'Ergebnis',
                cell: (row) => <Badge tone={runTone(row)}>{row.state_label}</Badge>,
              },
              { title: 'Auslöser', cell: (row) => row.requested_by ?? 'Zeitplan' },
              { title: 'Neustarts', cell: (row) => count(row.encoder_restarts) },
              {
                title: 'Details',
                cell: (row) => (
                  <button
                    type="button"
                    onClick={() => {
                      setSelected(row.id)
                    }}
                  >
                    Anzeigen
                  </button>
                ),
              },
            ]}
          />
        )}
      </Loaded>
      {selected && (
        <Panel title="Sitzung im Detail">
          <RunOutcome key={selected} id={selected} />
        </Panel>
      )}
    </>
  )
}
