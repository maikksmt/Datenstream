import { Suspense, lazy, useEffect, useState } from 'react'
import { fetchCatalog } from './api/client'
import type { DashboardCatalog } from './api/types'

/** Statischer Katalog: Jedes Dashboard wird hier ausdrücklich registriert. */
const DASHBOARDS: Record<string, React.ComponentType<{ stream: boolean }>> = {
  // Karte und Diagramm sind groß und werden erst mit dem Dashboard geladen.
  '/dashboards/pegel/': lazy(() => import('./dashboards/hydrology/PegelDashboard')),
}

const ControlCenter = lazy(() => import('./control/ControlCenter'))
const StagePage = lazy(() => import('./stage/StagePage'))
const STAGE = /^\/stage\/(run|preview)\/([0-9a-f-]{36})\/$/

export function App() {
  const path = window.location.pathname.replace(/\/*$/, '/')
  const stage = STAGE.exec(path)
  if (stage?.[1] && stage[2]) {
    return (
      <Suspense fallback={null}>
        <StagePage preview={stage[1] === 'preview'} id={stage[2]} />
      </Suspense>
    )
  }
  if (path.startsWith('/control/')) {
    return (
      <Suspense fallback={<p className="home">Control Center wird geladen.</p>}>
        <ControlCenter />
      </Suspense>
    )
  }
  const Dashboard = DASHBOARDS[path]
  if (Dashboard) {
    const stream = new URLSearchParams(window.location.search).get('mode') === 'stream'
    return (
      <Suspense fallback={<p className="home">Dashboard wird geladen.</p>}>
        <Dashboard stream={stream} />
      </Suspense>
    )
  }
  if (path === '/') return <Home />
  return (
    <main className="home">
      <h1>Seite nicht gefunden</h1>
      <p>
        <a href="/">Zur Übersicht der Dashboards</a>
      </p>
    </main>
  )
}

function Home() {
  const [catalog, setCatalog] = useState<DashboardCatalog | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    fetchCatalog(controller.signal)
      .then(setCatalog)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true)
      })
    return () => {
      controller.abort()
    }
  }, [])
  const known = catalog?.results.filter((item) => item.path in DASHBOARDS) ?? []
  return (
    <main className="home">
      <h1>Datenstream</h1>
      <p>
        <a href="/control/">Control Center (Anmeldung erforderlich)</a>
      </p>
      {catalog?.data_mode === 'demo' && (
        <p className="demo-badge">DEMO: fiktive Daten, keine Messwerte</p>
      )}
      {failed && <p>Die Übersicht ist derzeit nicht abrufbar. Bitte die Seite neu laden.</p>}
      {!failed && !catalog && <p>Dashboards werden geladen.</p>}
      {catalog && known.length === 0 && <p>Derzeit ist kein Dashboard aktiv.</p>}
      <ul>
        {known.map((item) => (
          <li key={item.slug} className="panel">
            <h2>
              <a href={item.path}>{item.title}</a>
            </h2>
            <p>{item.description}</p>
            <a href={`${item.path}?mode=stream`}>Streamansicht (1920 × 1080)</a>
          </li>
        ))}
      </ul>
    </main>
  )
}
