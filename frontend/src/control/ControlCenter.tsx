import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ControlError, call, intentKey, setCsrf } from './api'
import type { Session } from './api'
import { PERMISSIONS, SessionContext, useSession } from './context'
import type { Permission } from './context'
import { useLocation } from './router'
import { ConfirmButton, Dialog, ErrorNotice, Field, Link, useAction } from './ui'
import { AuditPage } from './pages/AuditPage'
import { DefaultsPage } from './pages/DefaultsPage'
import { OverviewPage } from './pages/OverviewPage'
import { ProfilePage } from './pages/ProfilePage'
import { ProfilesPage } from './pages/ProfilesPage'
import { RetentionPage } from './pages/RetentionPage'
import { SetupPage } from './pages/SetupPage'
import { SourcesPage } from './pages/SourcesPage'
import { SystemPage } from './pages/SystemPage'
import { YouTubePage } from './pages/YouTubePage'
import './control.css'

const NAVIGATION: { href: string; label: string; permission?: Permission }[] = [
  { href: '/control/', label: 'Übersicht' },
  { href: '/control/profiles/', label: 'Streams' },
  { href: '/control/sources/', label: 'Datenquellen' },
  { href: '/control/youtube/', label: 'YouTube' },
  { href: '/control/system/', label: 'System' },
  { href: '/control/retention/', label: 'Aufbewahrung' },
  { href: '/control/audit/', label: 'Protokoll', permission: 'audit' },
  { href: '/control/setup/', label: 'Einrichtung' },
]
const PROFILE = /^\/control\/profiles\/([0-9a-f-]{36})\/(?:([a-z]+)\/)?$/

export default function ControlCenter() {
  const [session, setSession] = useState<Session | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [question, setQuestion] = useState<{ resolve: (ok: boolean) => void } | null>(null)

  const accept = useCallback((value: Session) => {
    setCsrf(value.csrf_token)
    setSession(value)
    setError(null)
  }, [])
  const refresh = useCallback(async () => {
    try {
      accept(await call<Session>('GET', 'session/'))
    } catch (problem) {
      setError(problem)
    }
  }, [accept])
  useEffect(() => {
    document.title = 'Datenstream Control Center'
    let active = true
    call<Session>('GET', 'session/').then(
      (value) => {
        if (active) accept(value)
      },
      (problem: unknown) => {
        if (active) setError(problem)
      },
    )
    return () => {
      active = false
    }
  }, [accept])

  const expired = useCallback(() => {
    void refresh()
  }, [refresh])
  const confirmed = useCallback(async <T,>(action: () => Promise<T>): Promise<T> => {
    try {
      return await action()
    } catch (problem) {
      if (!(problem instanceof ControlError) || problem.code !== 'confirmation_required') {
        throw problem
      }
    }
    const agreed = await new Promise<boolean>((resolve) => {
      setQuestion({ resolve })
    })
    setQuestion(null)
    if (!agreed) throw new ControlError(0, 'cancelled', 'Abgebrochen')
    return action()
  }, [])

  const value = useMemo(
    () =>
      session && {
        session,
        can: (permission: Permission) =>
          session.user?.permissions.includes(PERMISSIONS[permission]) ?? false,
        expired,
        confirmed,
        refresh,
      },
    [session, expired, confirmed, refresh],
  )

  if (!value) {
    return (
      <div className="cc">
        <main className="cc-main">
          {error ? (
            <>
              <ErrorNotice error={error} />
              <button type="button" onClick={expired}>
                Erneut versuchen
              </button>
            </>
          ) : (
            <p className="cc-loading">Wird geladen …</p>
          )}
        </main>
      </div>
    )
  }
  return (
    <SessionContext value={value}>
      <div className="cc">
        {error !== null && (
          <div className="cc-main">
            <ErrorNotice error={error} />
            <button type="button" onClick={expired}>
              Anmeldung erneut prüfen
            </button>
          </div>
        )}
        {value.session.user ? <Shell /> : <Login onSession={accept} />}
        {question && <PasswordDialog onSession={accept} onDone={question.resolve} />}
      </div>
    </SessionContext>
  )
}

function DemoBar({ mode }: { mode: Session['data_mode'] }) {
  if (mode !== 'demo') return null
  return <p className="cc-demo">DEMO: fiktive Daten, keine Messwerte</p>
}

function Login({ onSession }: { onSession: (session: Session) => void }) {
  const { session } = useSession()
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (event: React.SubmitEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    try {
      onSession(
        await call<Session>('POST', 'login/', {
          username: form.get('username'),
          password: form.get('password'),
        }),
      )
    } catch (problem) {
      setError(problem)
      setBusy(false)
    }
  }
  return (
    <main className="cc-login">
      <DemoBar mode={session.data_mode} />
      <h1>Datenstream Control Center</h1>
      <form
        onSubmit={(event) => {
          void submit(event)
        }}
      >
        <Field label="Benutzername">
          <input name="username" autoComplete="username" autoCapitalize="none" required />
        </Field>
        <Field label="Passwort">
          <input name="password" type="password" autoComplete="current-password" required />
        </Field>
        <ErrorNotice error={error} />
        <button className="primary" disabled={busy}>
          {busy ? 'Anmeldung läuft …' : 'Anmelden'}
        </button>
      </form>
      <p>
        <a href="/">Zu den öffentlichen Dashboards</a>
      </p>
    </main>
  )
}

function PasswordDialog({
  onSession,
  onDone,
}: {
  onSession: (session: Session) => void
  onDone: (ok: boolean) => void
}) {
  const { session } = useSession()
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (event: React.SubmitEvent<HTMLFormElement>) => {
    event.preventDefault()
    const password = new FormData(event.currentTarget).get('password')
    setBusy(true)
    try {
      onSession(await call<Session>('POST', 'confirm/', { password }))
      onDone(true)
    } catch (problem) {
      setError(problem)
      setBusy(false)
    }
  }
  return (
    <Dialog
      title="Passwort bestätigen"
      onClose={() => {
        onDone(false)
      }}
    >
      <p>Diese Aktion ist besonders geschützt. Die Bestätigung gilt zehn Minuten.</p>
      <form
        onSubmit={(event) => {
          void submit(event)
        }}
      >
        <input
          type="text"
          name="username"
          autoComplete="username"
          value={session.user?.username ?? ''}
          readOnly
          hidden
        />
        <Field label="Passwort">
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            autoFocus
          />
        </Field>
        <ErrorNotice error={error} />
        <div className="cc-actions">
          <button className="primary" disabled={busy}>
            Bestätigen
          </button>
          <button
            type="button"
            onClick={() => {
              onDone(false)
            }}
          >
            Abbrechen
          </button>
        </div>
      </form>
    </Dialog>
  )
}

function Shell() {
  const { session, can, refresh } = useSession()
  const { path, query } = useLocation()
  const [menuAt, setMenuAt] = useState<string | null>(null)
  const { run, busy, feedback } = useAction()
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)
  useEffect(() => {
    const heading = main.current?.querySelector('h1')?.textContent
    const label = heading ?? NAVIGATION.findLast((item) => path.startsWith(item.href))?.label
    document.title = `${label ?? 'Control Center'} · Datenstream`
    // Nach einem Seitenwechsel beginnt Vorlesen und Tastaturbedienung beim neuen Inhalt.
    if (!first.current) main.current?.focus({ preventScroll: true })
    first.current = false
  }, [path])
  const open = menuAt === path
  const active = (href: string) => (href === '/control/' ? path === href : path.startsWith(href))
  return (
    <>
      <a className="cc-skip" href="#inhalt">
        Zum Inhalt
      </a>
      <header className="cc-top">
        <Link href="/control/" className="cc-brand">
          Datenstream
        </Link>
        <button
          type="button"
          className="cc-menu"
          aria-expanded={open}
          aria-controls="cc-nav"
          onClick={() => {
            setMenuAt(open ? null : path)
          }}
        >
          Menü
        </button>
        <nav id="cc-nav" className={open ? 'open' : ''} aria-label="Control Center">
          {NAVIGATION.filter((item) => !item.permission || can(item.permission)).map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active(item.href) ? 'page' : undefined}
            >
              {item.label}
            </Link>
          ))}
          <div className="cc-user">
            <span>
              {session.user?.username} · {session.user?.role}
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                void run(async () => {
                  await call('POST', 'logout/')
                  await refresh()
                })
              }}
            >
              Abmelden
            </button>
          </div>
        </nav>
        {can('operate') && (
          <ConfirmButton
            label="Not-Aus"
            title="Alle Streams stoppen?"
            confirmLabel="Alles stoppen"
            className="danger"
            disabled={busy}
            onConfirm={() => {
              void run(
                () => call('POST', 'emergency-stop/', { key: intentKey() }),
                'Not-Aus ausgelöst. Laufende Sitzungen werden beendet, Zeitpläne sind angehalten.',
              )
            }}
          >
            <p>
              Beendet alle laufenden Tests und Sendungen und hält alle Zeitpläne an.
              YouTube-Sendungen werden dabei endgültig abgeschlossen.
            </p>
          </ConfirmButton>
        )}
      </header>
      <DemoBar mode={session.data_mode} />
      <main className="cc-main" id="inhalt" ref={main} tabIndex={-1}>
        {feedback}
        <Page path={path} query={query} />
      </main>
    </>
  )
}

function Page({ path, query }: { path: string; query: URLSearchParams }) {
  const profile = PROFILE.exec(path)
  if (profile?.[1]) {
    return <ProfilePage key={profile[1]} id={profile[1]} tab={profile[2] ?? ''} />
  }
  switch (path) {
    case '/control/':
      return <OverviewPage />
    case '/control/profiles/':
      return <ProfilesPage />
    case '/control/defaults/':
      return <DefaultsPage />
    case '/control/sources/':
      return <SourcesPage />
    case '/control/system/':
      return <SystemPage />
    case '/control/retention/':
      return <RetentionPage />
    case '/control/youtube/':
      return <YouTubePage outcome={query.get('ergebnis')} />
    case '/control/audit/':
      return <AuditPage />
    case '/control/setup/':
      return <SetupPage />
    default:
      return (
        <>
          <h1>Seite nicht gefunden</h1>
          <p>
            <Link href="/control/">Zur Übersicht</Link>
          </p>
        </>
      )
  }
}
