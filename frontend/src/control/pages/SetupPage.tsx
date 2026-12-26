import type { Setup } from '../api'
import { Badge, Link, Loaded, Notice } from '../ui'
import type { Tone } from '../ui'
import { useResource } from '../useResource'

const STATE: Record<Setup['steps'][number]['state'], [Tone, string]> = {
  done: ['ok', 'erledigt'],
  open: ['bad', 'offen'],
  optional: ['idle', 'offen, nur für YouTube'],
}

export function SetupPage() {
  const resource = useResource<Setup>('setup/', 10_000)
  return (
    <>
      <h1>Einrichtung</h1>
      <Loaded resource={resource}>
        {(data) => (
          <>
            <Notice tone={data.complete ? 'ok' : 'warn'}>
              {data.complete
                ? 'Datenabruf und lokale Streams sind einsatzbereit.'
                : 'Für den lokalen Betrieb sind noch Schritte offen.'}
            </Notice>
            <ol className="cc-checks">
              {data.steps.map((step) => (
                <li key={step.key}>
                  <Badge tone={STATE[step.state][0]}>{STATE[step.state][1]}</Badge>
                  <div>
                    <strong>{step.label}</strong>
                    <p>{step.detail}</p>
                    {step.state !== 'done' && step.href && <Link href={step.href}>Öffnen</Link>}
                  </div>
                </li>
              ))}
            </ol>
          </>
        )}
      </Loaded>
    </>
  )
}
