import { call } from '../api'
import type { YouTube } from '../api'
import { useSession } from '../context'
import { at, count } from '../format'
import { Badge, Checks, ConfirmButton, Facts, Loaded, Notice, Panel, useAction } from '../ui'
import type { Tone } from '../ui'
import { useResource } from '../useResource'

const OUTCOME: Record<string, [Tone, string]> = {
  verbunden: ['ok', 'Der Kanal ist verbunden. Die Sendesperre bleibt aktiv, bis Sie sie aufheben.'],
  abgelaufen: ['bad', 'Die Autorisierung ist abgelaufen oder ungültig. Bitte erneut verbinden.'],
  abgelehnt: ['bad', 'Die Autorisierung wurde bei Google abgelehnt. Es wurde nichts verbunden.'],
  fehler: ['bad', 'Die Verbindung ist gescheitert. Der Grund steht im Protokoll.'],
}
const LIVE: Record<YouTube['connections'][number]['live_access'], [Tone, string]> = {
  available: ['ok', 'nicht abgewiesen'],
  not_enabled: ['warn', 'noch nicht freigeschaltet'],
  blocked: ['bad', 'gesperrt'],
  unknown: ['idle', 'noch nicht geprüft'],
}
const NAMES: Record<string, string> = {
  GOOGLE_OAUTH_CLIENT_ID: 'Client-ID aus der Google Cloud Console',
  GOOGLE_OAUTH_CLIENT_SECRET: 'Clientschlüssel aus der Google Cloud Console',
  CONTROL_BASE_URL: 'öffentliche Adresse dieses Control Centers',
  CREDENTIALS_KEYS: 'Schlüssel für die Verschlüsselung der Zugangsdaten',
}

export function YouTubePage({ outcome }: { outcome: string | null }) {
  const resource = useResource<YouTube>('youtube/', 15_000)
  const message = OUTCOME[outcome ?? '']
  return (
    <>
      <h1>YouTube</h1>
      {message && <Notice tone={message[0]}>{message[1]}</Notice>}
      <Loaded resource={resource}>
        {(data) => <Content data={data} set={resource.set} reload={resource.reload} />}
      </Loaded>
    </>
  )
}

/** Getrennte Voraussetzungen, damit erkennbar ist, woran es gerade liegt. */
function steps(data: YouTube) {
  const usable = data.connections.filter((item) => item.status === 'connected')
  const lost = data.connections.some((item) => item.status === 'reauth_required')
  const enabled = usable.some((item) => item.live_access === 'available')
  const pending = usable.find((item) => item.live_access !== 'available')
  return [
    {
      key: 'access',
      label: 'Google-Zugang auf dem Server hinterlegt',
      ok: data.configured,
      blocking: true,
      detail: data.configured
        ? 'Die Serverkonfiguration ist vollständig.'
        : `Es fehlt: ${data.missing_settings.map((name) => NAMES[name] ?? name).join(', ')}.`,
    },
    {
      key: 'connected',
      label: 'Kanal autorisiert',
      ok: usable.length > 0,
      blocking: true,
      detail:
        usable.length > 0
          ? `Verbunden: ${usable.map((item) => item.channel_title).join(', ')}.`
          : lost
            ? 'Die Autorisierung ist abgelaufen oder widerrufen. Bitte neu verbinden.'
            : 'Noch kein Kanal autorisiert.',
    },
    {
      key: 'live',
      label: 'Livestreams von YouTube freigeschaltet',
      ok: enabled ? true : pending && pending.live_access !== 'unknown' ? false : null,
      blocking: false,
      detail: enabled
        ? 'YouTube weist Livestreams dieses Kanals nicht ab.'
        : (pending?.live_detail ??
          'Lässt sich erst nach der Autorisierung prüfen. Die erste Freischaltung dauert bei YouTube bis zu 24 Stunden.'),
    },
    {
      key: 'writes',
      label: 'Sendesperre aufgehoben',
      ok: usable.some((item) => item.writes_enabled) ? true : null,
      blocking: false,
      detail: usable.some((item) => item.writes_enabled)
        ? 'Dieses System darf auf dem Kanal Sendungen anlegen.'
        : 'Die Sperre ist aktiv. Ohne Ihre Freigabe legt das System nichts auf YouTube an.',
    },
    {
      key: 'public',
      label: 'Öffentliche Sendungen freigegeben',
      ok: usable.some((item) => item.public_enabled) ? true : null,
      blocking: false,
      detail: usable.some((item) => item.public_enabled)
        ? 'Auch öffentliche Sendungen sind möglich.'
        : 'Möglich sind nur private und nicht gelistete Sendungen. Für die ersten Tests genügt das.',
    },
  ]
}

function Content({
  data,
  set,
  reload,
}: {
  data: YouTube
  set: (data: YouTube) => void
  reload: () => void
}) {
  const { can } = useSession()
  const { run, busy, feedback } = useAction()
  const allowed = can('youtube')
  const connect = () => {
    void run(async () => {
      const answer = await call<{ authorization_url: string }>('POST', 'youtube/connect/')
      window.location.assign(answer.authorization_url)
    })
  }
  return (
    <>
      {data.test_provider && (
        <Notice tone="warn">
          Testbetrieb: Ein lokaler Simulator ersetzt Google. Nichts erreicht YouTube.
        </Notice>
      )}
      <Panel title="Einrichtung">
        <Checks items={steps(data)} />
        {!data.configured && (
          <p>
            Als Weiterleitungsadresse in der Google Cloud Console eintragen:{' '}
            <code className="cc-wrap">
              {data.redirect_uri || 'nach Eintrag von CONTROL_BASE_URL'}
            </code>
          </p>
        )}
        {allowed ? (
          <button
            type="button"
            className="primary"
            disabled={busy || !data.configured}
            onClick={connect}
          >
            {data.connections.length > 0
              ? 'Kanal neu oder zusätzlich verbinden'
              : 'Kanal verbinden'}
          </button>
        ) : (
          <p className="cc-soft">Kanäle verbinden Administratoren.</p>
        )}
        <p className="cc-soft">
          Die Anmeldung findet bei Google statt; dieses System sieht Ihr Google-Passwort nie.
          Angefragt wird die Berechtigung zum Verwalten Ihres YouTube-Kontos, die für Livestreams
          nötig ist.
        </p>
      </Panel>
      {feedback}
      {data.connections.map((item) => {
        const path = `youtube/connections/${String(item.id)}`
        const connected = item.status === 'connected'
        return (
          <Panel
            key={item.id}
            title={item.channel_title}
            aside={
              <Badge tone={connected ? 'ok' : 'bad'}>
                {connected ? 'verbunden' : 'neue Autorisierung nötig'}
              </Badge>
            }
          >
            {item.status_detail && <Notice tone="bad">{item.status_detail}</Notice>}
            <Facts
              items={[
                [
                  'Kanal-ID',
                  <code key="i" className="cc-wrap">
                    {item.channel_id}
                  </code>,
                ],
                [
                  'Livestreams laut YouTube',
                  <Badge key="l" tone={LIVE[item.live_access][0]}>
                    {LIVE[item.live_access][1]}
                  </Badge>,
                ],
                [
                  'Freischaltung geprüft',
                  item.live_checked_at ? at(item.live_checked_at) : 'noch nicht',
                ],
                [
                  'Sendesperre',
                  <Badge key="w" tone={item.writes_enabled ? 'ok' : 'idle'}>
                    {item.writes_enabled ? 'aufgehoben' : 'aktiv'}
                  </Badge>,
                ],
                [
                  'Öffentliche Sendungen',
                  <Badge key="p" tone={item.public_enabled ? 'ok' : 'idle'}>
                    {item.public_enabled ? 'freigegeben' : 'gesperrt'}
                  </Badge>,
                ],
                ['Verbunden am', at(item.connected_at)],
                ['Zuletzt bestätigt', at(item.verified_at)],
              ]}
            />
            {item.live_access !== 'available' && <p className="cc-soft">{item.live_detail}</p>}
            {allowed && (
              <div className="cc-actions">
                <button
                  type="button"
                  disabled={busy || !connected}
                  onClick={() => {
                    void run(async () => {
                      set(await call<YouTube>('POST', `${path}/live-access/`))
                    }, 'Freischaltung geprüft.')
                  }}
                >
                  Freischaltung prüfen
                </button>
                {item.writes_enabled ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      void run(async () => {
                        set(await call<YouTube>('POST', `${path}/writes/`, { enabled: false }))
                      }, 'Sendesperre aktiviert.')
                    }}
                  >
                    Sendesperre aktivieren
                  </button>
                ) : (
                  <ConfirmButton
                    label="Sendesperre aufheben"
                    title="Sendesperre aufheben?"
                    disabled={busy || !connected}
                    onConfirm={() => {
                      void run(async () => {
                        set(await call<YouTube>('POST', `${path}/writes/`, { enabled: true }))
                      }, 'Sendesperre aufgehoben. Es wurde nichts gestartet.')
                    }}
                  >
                    <p>
                      Danach dürfen berechtigte Konten und freigegebene Zeitpläne auf „
                      {item.channel_title}“ Sendungen anlegen und starten. Jetzt startet noch
                      nichts.
                    </p>
                  </ConfirmButton>
                )}
                {item.public_enabled ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      void run(async () => {
                        set(await call<YouTube>('POST', `${path}/public/`, { enabled: false }))
                      }, 'Öffentliche Sendungen gesperrt.')
                    }}
                  >
                    Öffentlich sperren
                  </button>
                ) : (
                  <ConfirmButton
                    label="Öffentlich freigeben"
                    title="Öffentliche Sendungen freigeben?"
                    disabled={busy || !connected || !item.writes_enabled}
                    onConfirm={() => {
                      void run(async () => {
                        set(await call<YouTube>('POST', `${path}/public/`, { enabled: true }))
                      }, 'Öffentliche Sendungen freigegeben. Es wurde nichts gestartet.')
                    }}
                  >
                    <p>
                      Danach können Sendungen mit der Sichtbarkeit „öffentlich“ auf „
                      {item.channel_title}“ für alle sichtbar laufen, auch über freigegebene
                      Zeitpläne und die Wiederanlaufregel. Jetzt startet noch nichts.
                    </p>
                  </ConfirmButton>
                )}
                <ConfirmButton
                  label="Verbindung trennen"
                  title="Kanal trennen?"
                  className="danger"
                  disabled={busy}
                  onConfirm={() => {
                    void run(async () => {
                      const result = await call<{ revoked: boolean; detail: string }>(
                        'POST',
                        `${path}/disconnect/`,
                      )
                      reload()
                      if (!result.revoked) throw new Error(result.detail)
                    }, 'Zugriff widerrufen und lokale YouTube-Daten gelöscht.')
                  }}
                >
                  <p>
                    Der Zugriff wird bei Google widerrufen, gespeicherte Zugangsdaten und
                    YouTube-Angaben werden hier gelöscht. Videos und Sendungen auf YouTube bleiben
                    bestehen.
                  </p>
                </ConfirmButton>
              </div>
            )}
          </Panel>
        )
      })}
      <Panel title="API-Kontingent heute">
        <p>
          Geschätzt {count(data.quota.used)} von {count(data.quota.limit)} Einheiten verbraucht. Der
          Tag beginnt um Mitternacht kalifornischer Zeit.
        </p>
        {data.quota.exhausted && (
          <Notice tone="bad">
            Google weist weitere Anfragen bis zum nächsten Kontingenttag ab.
          </Notice>
        )}
        {!data.quota.exhausted && !data.quota.polling_available && (
          <Notice tone="warn">
            Statusabfragen sind ausgesetzt, damit Starten und Stoppen möglich bleiben.
          </Notice>
        )}
      </Panel>
      <p className="cc-soft">
        Für die Nutzung gelten die{' '}
        <a href="https://www.youtube.com/t/terms" target="_blank" rel="noreferrer">
          YouTube-Nutzungsbedingungen
        </a>{' '}
        und die{' '}
        <a href="https://policies.google.com/privacy" target="_blank" rel="noreferrer">
          Datenschutzerklärung von Google
        </a>
        . Den Zugriff können Sie auch in den{' '}
        <a href="https://myaccount.google.com/permissions" target="_blank" rel="noreferrer">
          Google-Kontoeinstellungen
        </a>{' '}
        widerrufen.
      </p>
    </>
  )
}
