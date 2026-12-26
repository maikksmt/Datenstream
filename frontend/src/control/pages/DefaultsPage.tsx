import { useState } from 'react'
import { call } from '../api'
import type { Configuration } from '../api'
import { ConfigForm } from '../ConfigForm'
import { useSession } from '../context'
import { Link, Loaded } from '../ui'
import { useResource } from '../useResource'

export function DefaultsPage() {
  const { session } = useSession()
  const resource = useResource<Configuration>('defaults/')
  const [saved, setSaved] = useState('')
  return (
    <>
      <p className="cc-soft">
        <Link href="/control/profiles/">Streams</Link>
      </p>
      <h1>Globale Standardwerte</h1>
      <p className="cc-soft">
        Gelten für alle Streams, die an dieser Stelle keine eigene Abweichung haben. Ändern können
        sie Administratoren.
      </p>
      <Loaded resource={resource}>
        {(data) => (
          <ConfigForm
            key={data.revision}
            configuration={data}
            withModule={false}
            readOnly={session.user?.role !== 'Administrator'}
            saved={saved}
            onSave={async (body) => {
              const next = await call<Configuration>('PUT', 'defaults/', body)
              resource.set(next)
              setSaved(`Als Version ${String(next.revision)} gespeichert.`)
            }}
          />
        )}
      </Loaded>
    </>
  )
}
