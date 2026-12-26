import { useEffect, useState } from 'react'
import { ControlError, call, fieldErrors } from './api'
import type { Configuration, Options, StationOption } from './api'
import { EFFECT_TEXT, GROUPS, withValue, withoutValue } from './configFields'
import type { FieldSpec, Values } from './configFields'
import { guardLeaving } from './router'
import { ErrorNotice, Field, Notice, Panel, useAction } from './ui'
import { useResource } from './useResource'

export function ConfigForm({
  configuration,
  readOnly,
  withModule,
  onSave,
  saved,
}: {
  configuration: Configuration
  readOnly: boolean
  withModule: boolean
  onSave: (body: { expected_revision: number; overrides: Values; note: string }) => Promise<void>
  saved: string
}) {
  const [draft, setDraft] = useState<Values>(configuration.overrides as Values)
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState<unknown>(null)
  const { run, busy, feedback } = useAction()
  const defaults = configuration.defaults as Values
  const changed = JSON.stringify(draft) !== JSON.stringify(configuration.overrides)
  const errors = new Map(
    problem instanceof ControlError
      ? fieldErrors(problem.fields).map((item) => [item.path, item.text])
      : [],
  )
  useEffect(() => {
    if (!changed) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warn)
    const release = guardLeaving(() =>
      window.confirm('Ungespeicherte Änderungen verwerfen und die Seite verlassen?'),
    )
    return () => {
      release()
      window.removeEventListener('beforeunload', warn)
    }
  }, [changed])
  const save = () =>
    run(async () => {
      setProblem(null)
      try {
        await onSave({ expected_revision: configuration.revision, overrides: draft, note })
      } catch (error) {
        // Feldfehler erscheinen am Feld, alles andere über die gemeinsame Rückmeldung.
        if (error instanceof ControlError && Object.keys(error.fields).length > 0) setProblem(error)
        else throw error
      }
    }, '')

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
    >
      {GROUPS.filter((group) => group.key !== 'module' || withModule).map((group) => (
        <Panel
          key={group.key}
          title={group.title}
          aside={
            <small className="cc-soft">
              {EFFECT_TEXT[configuration.effects[group.key] ?? 'immediate']}
            </small>
          }
        >
          <div className="cc-grid">
            {group.fields.map((field) => {
              const own = draft[group.key]?.[field.key]
              const value = own ?? defaults[group.key]?.[field.key]
              return (
                <div key={field.key} className="cc-setting">
                  <Input
                    field={field}
                    value={value}
                    disabled={readOnly || busy}
                    error={errors.get(`${group.key}.${field.key}`)}
                    onChange={(next) => {
                      setDraft((old) => withValue(old, group.key, field.key, next))
                    }}
                  />
                  {own !== undefined && !readOnly && (
                    <button
                      type="button"
                      className="cc-reset"
                      disabled={busy}
                      onClick={() => {
                        setDraft((old) => withoutValue(old, group.key, field.key))
                      }}
                    >
                      Abweichung aufheben
                    </button>
                  )}
                </div>
              )
            })}
          </div>
        </Panel>
      ))}
      {!readOnly && (
        <div className="cc-savebar">
          <ErrorNotice error={problem} />
          {feedback}
          {saved && !changed && <Notice tone="ok">{saved}</Notice>}
          <input
            aria-label="Notiz zur Änderung"
            placeholder="Notiz zur Änderung (optional)"
            value={note}
            maxLength={200}
            onChange={(event) => {
              setNote(event.target.value)
            }}
          />
          <button className="primary" disabled={busy || !changed}>
            {busy ? 'Wird gespeichert …' : 'Speichern'}
          </button>
          <button
            type="button"
            disabled={busy || !changed}
            onClick={() => {
              setDraft(configuration.overrides as Values)
              setProblem(null)
            }}
          >
            Verwerfen
          </button>
        </div>
      )}
    </form>
  )
}

interface InputProps {
  field: FieldSpec
  value: unknown
  disabled: boolean
  error?: string | undefined
  onChange: (value: unknown) => void
}

function Input({ field, value, disabled, error, onChange }: InputProps) {
  const label = field.unit ? `${field.label} (${field.unit})` : field.label
  const common = { disabled, 'aria-invalid': error ? true : undefined }
  switch (field.kind) {
    case 'switch':
      return (
        <label className="cc-check">
          <input
            type="checkbox"
            checked={value === true}
            {...common}
            onChange={(event) => {
              onChange(event.target.checked)
            }}
          />{' '}
          <span>
            {field.label}
            {field.hint && <small>{field.hint}</small>}
            {error && <small className="cc-error">{error}</small>}
          </span>
        </label>
      )
    case 'select':
      return (
        <Field label={label} hint={field.hint} error={error}>
          <select
            value={String(value as string | number)}
            {...common}
            onChange={(event) => {
              const chosen = field.choices?.find(([key]) => String(key) === event.target.value)
              if (chosen) onChange(chosen[0])
            }}
          >
            {field.choices?.map(([key, text]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ))}
          </select>
        </Field>
      )
    case 'number':
      return (
        <Field label={label} hint={field.hint} error={error}>
          <NumberInput value={value as number} field={field} {...common} onChange={onChange} />
        </Field>
      )
    case 'textarea':
      return (
        <Field label={label} hint={field.hint} error={error}>
          <textarea
            rows={5}
            maxLength={field.max}
            value={value as string}
            {...common}
            onChange={(event) => {
              onChange(event.target.value)
            }}
          />
        </Field>
      )
    case 'waters':
      return <Waters {...{ field, value, disabled, error, onChange }} />
    case 'stations':
      return <Stations {...{ field, value, disabled, error, onChange }} />
    case 'bounds':
      return <Bounds {...{ field, value, disabled, error, onChange }} />
    case 'text':
      return (
        <Field label={label} hint={field.hint} error={error}>
          <input
            maxLength={field.max}
            value={value as string}
            {...common}
            onChange={(event) => {
              onChange(event.target.value)
            }}
          />
        </Field>
      )
  }
}

/** Behält die Eingabe als Text, damit ein leeres Feld nicht zur 0 wird. */
function NumberInput({
  value,
  field,
  onChange,
  ...rest
}: {
  value: number
  field: Pick<FieldSpec, 'min' | 'max'>
  disabled: boolean
  onChange: (value: number) => void
}) {
  const [text, setText] = useState(String(value))
  const [known, setKnown] = useState(value)
  if (known !== value) {
    setKnown(value)
    if (Number(text) !== value) setText(String(value))
  }
  return (
    <input
      type="number"
      inputMode="decimal"
      step="any"
      required
      min={field.min}
      max={field.max}
      value={text}
      {...rest}
      onChange={(event) => {
        setText(event.target.value)
        const next = event.target.valueAsNumber
        if (Number.isFinite(next)) {
          setKnown(next)
          onChange(next)
        }
      }}
    />
  )
}

function Chips({
  items,
  disabled,
  onChange,
  name,
}: {
  items: string[]
  disabled: boolean
  onChange: (items: string[]) => void
  name: (item: string) => string
}) {
  return (
    <ul className="cc-chips">
      {items.map((item) => (
        <li key={item}>
          {name(item)}
          <button
            type="button"
            disabled={disabled}
            aria-label={`${name(item)} entfernen`}
            onClick={() => {
              onChange(items.filter((other) => other !== item))
            }}
          >
            ×
          </button>
        </li>
      ))}
    </ul>
  )
}

function Waters({ field, value, disabled, error, onChange }: InputProps) {
  const options = useResource<Options>('options/')
  const chosen = value as string[]
  return (
    <div className="cc-field">
      <Field label={field.label} hint={field.hint} error={error ?? options.error ?? undefined}>
        <select
          value=""
          disabled={disabled}
          onChange={(event) => {
            onChange([...chosen, event.target.value])
          }}
        >
          <option value="">Gewässer hinzufügen …</option>
          {options.data?.waters
            .filter((item) => !chosen.includes(item))
            .map((item) => (
              <option key={item}>{item}</option>
            ))}
        </select>
      </Field>
      <Chips items={chosen} disabled={disabled} onChange={onChange} name={(item) => item} />
    </div>
  )
}

function Stations({ field, value, disabled, error, onChange }: InputProps) {
  const chosen = value as string[]
  const [search, setSearch] = useState('')
  const [term, setTerm] = useState('')
  const [names, setNames] = useState<Record<string, string>>({})
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setTerm(search.trim())
    }, 300)
    return () => {
      window.clearTimeout(timer)
    }
  }, [search])
  const found = useResource<{ results: StationOption[] }>(
    term.length >= 2 ? `options/stations/?search=${encodeURIComponent(term)}` : null,
  )
  const missing = chosen.filter((id) => !(id in names)).join(',')
  useEffect(() => {
    if (!missing) return
    const controller = new AbortController()
    call<{ results: StationOption[] }>(
      'GET',
      `options/stations/?ids=${encodeURIComponent(missing)}`,
      undefined,
      controller.signal,
    ).then(
      ({ results }) => {
        const loaded = Object.fromEntries(results.map((item) => [item.external_id, item.name]))
        setNames((old) => ({
          ...Object.fromEntries(missing.split(',').map((id) => [id, `unbekannt (${id})`])),
          ...old,
          ...loaded,
        }))
      },
      () => undefined, // Die Kennung bleibt dann als Name stehen.
    )
    return () => {
      controller.abort()
    }
  }, [missing])
  return (
    <div className="cc-field">
      <Field label={field.label} hint={field.hint} error={error}>
        <input
          type="search"
          value={search}
          placeholder="Name eingeben, mindestens zwei Zeichen"
          disabled={disabled}
          onChange={(event) => {
            setSearch(event.target.value)
          }}
        />
      </Field>
      {term.length >= 2 && found.data && (
        <ul className="cc-results">
          {found.data.results
            .filter((item) => !chosen.includes(item.external_id))
            .slice(0, 8)
            .map((item) => (
              <li key={item.external_id}>
                <button
                  type="button"
                  onClick={() => {
                    setNames((old) => ({ ...old, [item.external_id]: item.name }))
                    onChange([...chosen, item.external_id])
                    setSearch('')
                  }}
                >
                  {item.name} <small>{item.water}</small>
                </button>
              </li>
            ))}
          {found.data.results.length === 0 && <li className="cc-soft">Nichts gefunden.</li>}
        </ul>
      )}
      <Chips
        items={chosen}
        disabled={disabled}
        onChange={onChange}
        name={(item) => names[item] ?? item}
      />
    </div>
  )
}

const SIDES = ['Westen', 'Süden', 'Osten', 'Norden']

function Bounds({ field, value, disabled, error, onChange }: InputProps) {
  const bounds = value as number[]
  return (
    <fieldset className="cc-bounds">
      <legend>{field.label} (Grad, WGS84)</legend>
      {SIDES.map((side, index) => (
        <Field key={side} label={side}>
          <NumberInput
            value={bounds[index] ?? 0}
            field={{}}
            disabled={disabled}
            onChange={(next) => {
              onChange(bounds.map((old, position) => (position === index ? next : old)))
            }}
          />
        </Field>
      ))}
      {error && <small className="cc-error">{error}</small>}
    </fieldset>
  )
}
