import { useState } from 'react'
import { call, intentKey } from '../api'
import type { ProfileSummary, Readiness, RunDetail, RunKind } from '../api'
import { ago, at, bytes, count, duration, number } from '../format'
import { EXTERNAL, KIND, PRIVACY, TRIGGER, profileTone, runTone } from '../status'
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
  const encoding = active?.state === 'starting' || active?.state === 'running'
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
          {Object.values(profile.pending_effects).includes('renderer_restart') &&
            ' Video-Einstellungen übernimmt ein Neustart des Encoders.'}
        </Notice>
      )}
      <div className="cc-split">
        <Preview profile={profile} />
        <Panel title={active ? KIND[active.kind] : 'Starten'}>
          {active ? (
            <>
              <LiveFacts id={active.id} />
              <h3>Encoder</h3>
              <div className="cc-actions">
                {active.encoder_paused ? (
                  <button
                    type="button"
                    className="primary"
                    disabled={busy || !broadcast || active.state === 'stopping'}
                    onClick={() => {
                      act('continue', 'Encoder wird fortgesetzt.')
                    }}
                  >
                    Encoder fortsetzen
                  </button>
                ) : (
                  <>
                    <ConfirmButton
                      label="Encoder neu starten"
                      title="Encoder neu starten?"
                      disabled={busy || !operate || !encoding}
                      onConfirm={() => {
                        act('restart', 'Encoder-Neustart angefordert.')
                      }}
                    >
                      <p>
                        Browser und Encoder starten neu. Das Bild ist für einige Sekunden
                        unterbrochen, die Sendung bleibt dieselbe.
                      </p>
                    </ConfirmButton>
                    {sending && (
                      <ConfirmButton
                        label="Encoder anhalten"
                        title="Encoder anhalten?"
                        disabled={busy || !operate || active.state === 'stopping'}
                        onConfirm={() => {
                          act('pause', 'Encoder wird angehalten. Die Sendung bleibt offen.')
                        }}
                      >
                        <p>
                          Es wird kein Video mehr gesendet. Die Sendung auf YouTube bleibt offen;
                          Zuschauer sehen bis zum Fortsetzen kein neues Bild. YouTube kann eine
                          Sendung ohne Video nach längerer Zeit selbst beenden.
                        </p>
                      </ConfirmButton>
                    )}
                  </>
                )}
              </div>
              <h3>{sending ? 'Sendung' : 'Test'}</h3>
              <div className="cc-actions">
                <ConfirmButton
                  label={
                    active.state === 'stopping'
                      ? 'Wird beendet …'
                      : sending
                        ? 'Sendung endgültig beenden'
                        : 'Test beenden'
                  }
                  title={sending ? 'Sendung endgültig beenden?' : 'Lokalen Test beenden?'}
                  className="danger"
                  disabled={busy || !operate || active.state === 'stopping'}
                  onConfirm={() => {
                    act('stop', 'Stop angefordert. Der Status zeigt, wann er vollzogen ist.')
                  }}
                >
                  <StopText external={sending} />
                </ConfirmButton>
              </div>
              <h3>Anzeige</h3>
              <LiveSwitches profile={profile} reload={reload} />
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
          {profile.last_run.youtube && (
            <Notice tone={profile.last_run.youtube.external === 'closed' ? 'ok' : 'warn'}>
              YouTube: {EXTERNAL[profile.last_run.youtube.external]}
              {profile.last_run.youtube.error && `. ${profile.last_run.youtube.error}`}
            </Notice>
          )}
          {profile.last_run.replace_at && (
            <Notice tone="warn">
              Laut Wiederanlaufregel folgt um {at(profile.last_run.replace_at)} eine
              Ersatzübertragung. „Vormerkung aufheben“ verhindert sie.
              <button
                type="button"
                disabled={busy || !operate}
                onClick={() => {
                  act('stop', 'Vormerkung aufgehoben. Es startet nichts von selbst.')
                }}
              >
                Vormerkung aufheben
              </button>
            </Notice>
          )}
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

export function StopText({ external }: { external: boolean }) {
  return (
    <p>
      {external
        ? 'Der Encoder stoppt und die YouTube-Sendung wird endgültig abgeschlossen. Sie lässt sich nicht fortsetzen; ein neuer Start legt eine neue Sendung an.'
        : 'Die Testaufnahme wird danach automatisch geprüft.'}
    </p>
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
  return (
    <>
      {profile.maintenance && (
        <Notice tone="warn">
          Das Wartungsbild ist eingeschaltet. Gesendet würde nur der Wartungshinweis.
        </Notice>
      )}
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
          : 'Sendet Video an eine Sendung auf YouTube.'}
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
            {data.plan && <PlanText plan={data.plan} />}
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
                disabled={busy || !data.startable || !allowed || !data.plan}
                onConfirm={() => {
                  act('start', 'Sendung angefordert. YouTube bestätigt jeden Schritt einzeln.', {
                    kind,
                  })
                }}
              >
                {data.plan && <PlanText plan={data.plan} />}
              </ConfirmButton>
            )}
            {!allowed && <p className="cc-soft">Ihrem Konto fehlt dafür die Freigabe.</p>}
          </>
        )}
      </Loaded>
    </>
  )
}

function PlanText({ plan }: { plan: NonNullable<Readiness['plan']> }) {
  return (
    <>
      <p>
        {plan.existing ? 'Verwendet wird die vorhandene Sendung' : 'Angelegt wird die Sendung'} „
        {plan.title}“ auf {plan.channel ? `„${plan.channel}“` : 'dem verbundenen Kanal'},
        Sichtbarkeit <strong>{PRIVACY[plan.privacy ?? ''] ?? 'unbekannt'}</strong>.
      </p>
      <p>
        {plan.goes_live ? (
          <strong>Sie geht ohne weitere Rückfrage live, sobald YouTube das Video empfängt.</strong>
        ) : (
          'Sie bleibt zunächst in der Vorschau. Live geht sie erst, wenn Sie sie live schalten.'
        )}
      </p>
      {plan.test_provider && <p>Testbetrieb mit Simulator: Nichts erreicht YouTube.</p>}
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
    <div className="cc-actions">
      {profile.maintenance ? (
        <button
          type="button"
          disabled={disabled}
          onClick={() => {
            change({ maintenance: false })
          }}
        >
          Wartungsbild beenden
        </button>
      ) : (
        <ConfirmButton
          label="Wartungsbild zeigen"
          title="Wartungsbild zeigen?"
          disabled={disabled}
          onConfirm={() => {
            change({ maintenance: true })
          }}
        >
          <p>
            Zuschauer sehen statt Karte und Pegeln nur den Wartungshinweis, bis Sie ihn beenden.
            Video und Sendung laufen weiter.
          </p>
        </ConfirmButton>
      )}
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
      {profile.rotation_paused && (
        <small className="cc-soft">Im Bild bleibt dieselbe Fokusstation stehen.</small>
      )}
      {feedback}
    </div>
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
  const running = profile.run?.state === 'running' && !profile.run.encoder_paused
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

export function SentImage({ id, beat }: { id: string; beat: number }) {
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
              {
                title: 'Auslöser',
                cell: (row) =>
                  row.trigger === 'manual'
                    ? (row.requested_by ?? '–')
                    : (TRIGGER[row.trigger] ?? row.trigger),
              },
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
