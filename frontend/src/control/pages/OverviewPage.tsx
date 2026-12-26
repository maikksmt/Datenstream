import { call, intentKey } from '../api'
import type { Overview, ProfileSummary } from '../api'
import { ago, at, bytes, count, number } from '../format'
import { KIND, profileTone } from '../status'
import { Badge, ConfirmButton, Facts, Link, Loaded, Notice, Panel, useAction } from '../ui'
import { useResource } from '../useResource'
import { SentImage, StopText } from './ProfilePage'

const SYSTEM: Record<Overview['data']['system_state'], [string, 'ok' | 'warn' | 'bad']> = {
  ok: ['Abruf planmäßig', 'ok'],
  building: ['Historie wird aufgebaut', 'warn'],
  degraded: ['Abruf gestört', 'bad'],
  initial: ['noch keine Daten', 'warn'],
}

export function OverviewPage() {
  const resource = useResource<Overview>('overview/', 5000)
  return (
    <>
      <h1>Übersicht</h1>
      <Loaded resource={resource}>
        {(data) => {
          const [text, tone] = SYSTEM[data.data.system_state]
          return (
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
              {data.schedules_paused && (
                <Notice tone="warn">
                  Alle Zeitpläne sind angehalten. Fortsetzen unter{' '}
                  <Link href="/control/system/">System</Link>.
                </Notice>
              )}
              <div className="cc-tiles">
                <Tile
                  value={`${String(data.streams.active)} / ${String(data.streams.configured)}`}
                  label="Streams aktiv"
                  note={`${String(data.streams.live)} bestätigt live · ${String(data.streams.failed)} gestört`}
                />
                <Tile
                  value={`${String(data.capacity.used)} / ${String(data.capacity.total)}`}
                  label="Encoderplätze belegt"
                  note={`${String(data.capacity.runners_online)} Runner · ${String(data.capacity.queued)} wartend`}
                />
                <Tile
                  value={count(data.data.stations)}
                  label="Stationen"
                  note={`${count(data.data.measurement_rows)} Messwerte (Schätzung)`}
                />
                <Tile
                  value={bytes(data.database_bytes)}
                  label="Datenbank"
                  note={`${count(data.data.imports_24h.total)} Importe in 24 h, ${count(data.data.imports_24h.failed)} fehlgeschlagen`}
                />
              </div>
              <p className="cc-line">
                <Badge tone={tone}>{text}</Badge> letzter erfolgreicher Abruf{' '}
                {at(data.data.last_import_at)}
              </p>
              <h2>Streams</h2>
              <div className="cc-cards">
                {data.profiles.map((profile) => (
                  <ProfileCard key={profile.id} profile={profile} reload={resource.reload} />
                ))}
              </div>
            </>
          )
        }}
      </Loaded>
    </>
  )
}

function Tile({ value, label, note }: { value: string; label: string; note: string }) {
  return (
    <div className="cc-tile">
      <strong>{value}</strong>
      <span>{label}</span>
      <small>{note}</small>
    </div>
  )
}

export function ProfileCard({ profile, reload }: { profile: ProfileSummary; reload: () => void }) {
  const { run } = profile
  return (
    <Panel
      title={profile.name}
      aside={<Badge tone={profileTone(profile.status)}>{profile.status_label}</Badge>}
    >
      <p className="cc-soft">{profile.description}</p>
      {run?.state === 'running' && !run.encoder_paused && (
        <SentImage id={run.id} beat={run.metrics.frames ?? 0} />
      )}
      <Facts
        items={[
          ['Modul', profile.module_title],
          ['Datenquelle', profile.source ?? 'keine'],
          [
            'Letzter Abruf',
            profile.data.last_import_at ? ago(profile.data.last_import_at) : 'keiner',
          ],
          ['YouTube-Kanal', profile.target?.name ?? 'keiner'],
          ['Gewünscht', profile.desired_state === 'running' ? 'läuft' : 'aus'],
          ['Aktuelle Pegel', `${count(profile.data.fresh)} von ${count(profile.data.stations)}`],
          [
            'Neueste Messung',
            profile.data.age_seconds === null
              ? 'keine'
              : `vor ${String(Math.round(profile.data.age_seconds / 60))} min`,
          ],
          ...(run
            ? ([
                [
                  KIND[run.kind],
                  `seit ${ago(run.started_at ?? run.created_at).replace('vor ', '')}`,
                ],
                ['Bildrate', number(run.metrics.fps, 'Bilder/s')],
              ] as [string, string][])
            : []),
          ...(profile.next_start_at
            ? ([['Nächster Start', at(profile.next_start_at)]] as [string, string][])
            : []),
        ]}
      />
      {!run && profile.last_run?.error && <p className="cc-error">{profile.last_run.error}</p>}
      <div className="cc-actions">
        <Link className="cc-button" href={`/control/profiles/${profile.id}/`}>
          Steuern
        </Link>
        {!profile.archived && <QuickActions profile={profile} reload={reload} />}
      </div>
    </Panel>
  )
}

/** Die häufigsten Handgriffe ohne Umweg; externe Sendungen starten nur auf der Detailseite. */
function QuickActions({ profile, reload }: { profile: ProfileSummary; reload: () => void }) {
  const { run, busy, feedback } = useAction()
  const act = (path: string, body: object, success: string) => {
    const key = intentKey()
    void run(() => call('POST', `profiles/${profile.id}/${path}/`, { key, ...body }), success).then(
      reload,
    )
  }
  const active = profile.run
  return (
    <>
      {active ? (
        <ConfirmButton
          label={active.kind === 'broadcast' ? 'Sendung beenden' : 'Test beenden'}
          title={active.kind === 'broadcast' ? 'Sendung beenden?' : 'Lokalen Test beenden?'}
          className="danger"
          disabled={busy || !profile.allowed.operate || active.state === 'stopping'}
          onConfirm={() => {
            act('stop', {}, 'Stop angefordert.')
          }}
        >
          <StopText external={active.kind === 'broadcast'} />
        </ConfirmButton>
      ) : (
        <button
          type="button"
          disabled={busy || !profile.allowed.operate || !profile.enabled}
          onClick={() => {
            act('start', { kind: 'local_test' }, 'Lokaler Test angefordert.')
          }}
        >
          Lokalen Test starten
        </button>
      )}
      {feedback}
    </>
  )
}
