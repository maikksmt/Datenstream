import type { Overview, ProfileSummary } from '../api'
import { ago, at, bytes, count, number } from '../format'
import { KIND, profileTone } from '../status'
import { Badge, Facts, Link, Loaded, Notice, Panel } from '../ui'
import { useResource } from '../useResource'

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
                  <ProfileCard key={profile.id} profile={profile} />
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

export function ProfileCard({ profile }: { profile: ProfileSummary }) {
  const { run } = profile
  return (
    <Panel
      title={profile.name}
      aside={<Badge tone={profileTone(profile.status)}>{profile.status_label}</Badge>}
    >
      <p className="cc-soft">{profile.description}</p>
      <Facts
        items={[
          ['Datenquelle', profile.source ?? 'keine'],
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
      <Link className="cc-button" href={`/control/profiles/${profile.id}/`}>
        Steuern
      </Link>
    </Panel>
  )
}
