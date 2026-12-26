import { Component, type ReactNode } from 'react'

const RELOAD_MS = 15_000

interface State {
  failed: boolean
}

/**
 * Letzte Absicherung für den Dauerbetrieb: Ein Darstellungsfehler oder ein nach einem
 * Update fehlender Programmteil führt zu Hinweis und Neuladen statt zu einer leeren Seite.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  override state: State = { failed: false }
  private timer: number | undefined

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  override componentDidCatch() {
    window.clearTimeout(this.timer)
    this.timer = window.setTimeout(() => {
      window.location.reload()
    }, RELOAD_MS)
  }

  override componentWillUnmount() {
    window.clearTimeout(this.timer)
  }

  override render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="home" role="alert">
        <h1>Anzeige unterbrochen</h1>
        <p>Die Darstellung ist fehlgeschlagen. Die Seite wird gleich automatisch neu geladen.</p>
        <p>Keine amtliche Hochwasserwarnung.</p>
      </main>
    )
  }
}
