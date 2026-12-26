import { useEffect, useId, useRef, useState } from 'react'
import { ControlError, fieldErrors } from './api'
import { useSession } from './context'
import { navigate } from './router'
import type { Resource } from './useResource'

export type Tone = 'ok' | 'active' | 'warn' | 'bad' | 'idle'
const SYMBOL: Record<Tone, string> = { ok: '✓', active: '●', warn: '!', bad: '✕', idle: '○' }

/** Zustand immer mit Zeichen und Text, nie nur über die Farbe. */
export function Badge({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return (
    <span className={`cc-badge ${tone}`}>
      <span aria-hidden="true">{SYMBOL[tone]}</span> {children}
    </span>
  )
}

export function Link({ href, children, ...rest }: React.ComponentProps<'a'> & { href: string }) {
  return (
    <a
      href={href}
      {...rest}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
        event.preventDefault()
        navigate(href)
        window.scrollTo(0, 0)
      }}
    >
      {children}
    </a>
  )
}

export function Panel({
  title,
  aside,
  children,
}: {
  title?: string
  aside?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <section className="cc-panel">
      {(title || aside) && (
        <header>
          {title && <h2>{title}</h2>}
          {aside}
        </header>
      )}
      {children}
    </section>
  )
}

export function Facts({ items }: { items: [string, React.ReactNode][] }) {
  return (
    <dl className="cc-facts">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Notice({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return (
    <div className={`cc-notice ${tone}`} role={tone === 'bad' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}

export function ErrorNotice({ error }: { error: unknown }) {
  if (!error) return null
  const details = error instanceof ControlError ? fieldErrors(error.fields) : []
  return (
    <Notice tone="bad">
      <p>{error instanceof Error ? error.message : 'Unbekannter Fehler'}</p>
      {details.length > 0 && (
        <ul>
          {details.map((item) => (
            <li key={item.path + item.text}>
              {item.path && <code>{item.path}</code>} {item.text}
            </li>
          ))}
        </ul>
      )}
    </Notice>
  )
}

/** Lade- und Fehlerzustand; ein veralteter Stand bleibt sichtbar und wird so benannt. */
export function Loaded<T>({
  resource,
  children,
}: {
  resource: Resource<T>
  children: (data: T) => React.ReactNode
}) {
  return (
    <>
      {resource.error && (
        <Notice tone="bad">
          <p>
            {resource.error}
            {resource.data !== null && ' Angezeigt wird der letzte bekannte Stand.'}
          </p>
          <button type="button" onClick={resource.reload}>
            Erneut laden
          </button>
        </Notice>
      )}
      {resource.data === null
        ? !resource.error && <p className="cc-loading">Wird geladen …</p>
        : children(resource.data)}
    </>
  )
}

/** Aktion mit Wartezustand; verhindert Doppelklicks und zeigt den Fehler am Knopf. */
export function useAction() {
  const { confirmed, expired } = useSession()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [done, setDone] = useState('')
  const running = useRef(false)
  const run = async (action: () => Promise<unknown>, success = '') => {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    setDone('')
    try {
      await confirmed(action)
      setDone(success)
      return true
    } catch (problem) {
      if (problem instanceof ControlError && problem.status === 401) expired()
      else if (!(problem instanceof ControlError && problem.code === 'cancelled')) setError(problem)
      return false
    } finally {
      running.current = false
      setBusy(false)
    }
  }
  const feedback = (
    <>
      <ErrorNotice error={error} />
      {done && <Notice tone="ok">{done}</Notice>}
    </>
  )
  return { run, busy, feedback }
}

export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string
  onClose: () => void
  children: React.ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const heading = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => {
      dialog?.close()
    }
  }, [])
  return (
    <dialog
      ref={ref}
      className="cc-dialog"
      aria-labelledby={heading}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
    >
      <h2 id={heading}>{title}</h2>
      {children}
    </dialog>
  )
}

/** Knopf mit Rückfrage, die die Folgen ausdrücklich nennt. */
export function ConfirmButton({
  label,
  title,
  children,
  confirmLabel = label,
  onConfirm,
  disabled,
  className,
}: {
  label: string
  title: string
  children: React.ReactNode
  confirmLabel?: string
  onConfirm: () => void
  disabled?: boolean
  className?: string
}) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button
        type="button"
        className={className}
        disabled={disabled}
        onClick={() => {
          setOpen(true)
        }}
      >
        {label}
      </button>
      {open && (
        <Dialog
          title={title}
          onClose={() => {
            setOpen(false)
          }}
        >
          <div className="cc-dialog-text">{children}</div>
          <div className="cc-actions">
            <button
              type="button"
              className={className ?? 'primary'}
              onClick={() => {
                setOpen(false)
                onConfirm()
              }}
            >
              {confirmLabel}
            </button>
            <button
              type="button"
              onClick={() => {
                setOpen(false)
              }}
            >
              Abbrechen
            </button>
          </div>
        </Dialog>
      )}
    </>
  )
}

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: React.ReactNode
  hint?: React.ReactNode
  error?: string | undefined
  children: React.ReactNode
}) {
  return (
    <label className="cc-field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
      {error && <small className="cc-error">{error}</small>}
    </label>
  )
}

/** Tabelle, die auf schmalen Bildschirmen zu beschrifteten Karten wird. */
export function Table<T>({
  columns,
  rows,
  rowKey,
  empty,
}: {
  columns: { title: string; cell: (row: T) => React.ReactNode }[]
  rows: T[]
  rowKey: (row: T) => string | number
  empty: string
}) {
  if (rows.length === 0) return <p className="cc-empty">{empty}</p>
  return (
    <table className="cc-table">
      <thead>
        <tr>
          {columns.map((column) => (
            <th key={column.title} scope="col">
              {column.title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={rowKey(row)}>
            {columns.map((column) => (
              <td key={column.title} data-label={column.title}>
                {column.cell(row)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function Checks({
  items,
}: {
  items: { key: string; label: string; ok: boolean | null; detail: string; blocking: boolean }[]
}) {
  return (
    <ul className="cc-checks">
      {items.map((item) => {
        const tone: Tone = item.ok
          ? 'ok'
          : item.ok === null
            ? 'idle'
            : item.blocking
              ? 'bad'
              : 'warn'
        const text = { ok: 'erfüllt', bad: 'fehlt', warn: 'Hinweis', idle: 'offen', active: '' }[
          tone
        ]
        return (
          <li key={item.key}>
            <Badge tone={tone}>{text}</Badge>
            <div>
              <strong>{item.label}</strong>
              <p>{item.detail}</p>
            </div>
          </li>
        )
      })}
    </ul>
  )
}
