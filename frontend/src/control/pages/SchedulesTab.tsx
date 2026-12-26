import { useState } from 'react'
import { call } from '../api'
import type { ProfileSummary, RunKind, Schedule, ScheduleList } from '../api'
import { at, date } from '../format'
import { KIND } from '../status'
import { Badge, ConfirmButton, Facts, Field, Loaded, Notice, Panel, useAction } from '../ui'
import { useResource } from '../useResource'

const DAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']
const OCCURRENCE: Record<string, string> = {
  started: 'gestartet',
  skipped: 'übersprungen',
  missed: 'verpasst',
}

export function SchedulesTab({ profile }: { profile: ProfileSummary }) {
  const path = `profiles/${profile.id}/schedules/`
  const schedules = useResource<ScheduleList>(path, 15_000)
  const [editing, setEditing] = useState<Schedule | 'new' | null>(null)
  const { run, busy, feedback } = useAction()
  const allowed = (kind: RunKind) =>
    kind === 'broadcast' ? profile.allowed.broadcast : profile.allowed.operate
  const act = (action: () => Promise<unknown>, success: string) => {
    void run(action, success).then(schedules.reload)
  }
  return (
    <>
      {feedback}
      <Loaded resource={schedules}>
        {(data) => (
          <>
            {data.paused && (
              <Notice tone="warn">
                Alle Zeitpläne sind angehalten. Es startet nichts von selbst.
              </Notice>
            )}
            {data.results.length === 0 && <p className="cc-empty">Noch kein Zeitplan.</p>}
            {data.results.map((item) => (
              <Panel
                key={item.id}
                title={item.name}
                aside={
                  <Badge tone={item.enabled ? 'ok' : 'idle'}>
                    {item.enabled ? 'freigegeben' : 'nicht freigegeben'}
                  </Badge>
                }
              >
                <Facts
                  items={[
                    ['Art', KIND[item.kind]],
                    [
                      'Wann',
                      `${item.date ? date(item.date) : item.weekdays.map((day) => DAYS[day]).join(', ')} um ${item.start_time} Uhr`,
                    ],
                    ['Dauer', `${String(item.duration_minutes)} min`],
                    [
                      'Freigabe',
                      item.approved_at
                        ? `${item.approved_by ?? '–'}, ${at(item.approved_at)}`
                        : 'keine',
                    ],
                    ['Nächste Termine', item.upcoming.slice(0, 3).map(at).join(' · ') || 'keine'],
                  ]}
                />
                {item.notice && (
                  <Notice tone="warn">{item.notice} Bitte prüfen und neu freigeben.</Notice>
                )}
                {item.history.length > 0 && (
                  <details>
                    <summary>Bisherige Termine</summary>
                    <ul>
                      {item.history.map((row) => (
                        <li key={row.starts_at}>
                          {at(row.starts_at)}: {OCCURRENCE[row.state] ?? row.state} {row.detail}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
                <div className="cc-actions">
                  {!allowed(item.kind) ? null : item.enabled ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        act(
                          () => call('POST', `${path}${item.id}/enable/`, { enabled: false }),
                          'Freigabe zurückgenommen.',
                        )
                      }}
                    >
                      Freigabe zurücknehmen
                    </button>
                  ) : (
                    <ConfirmButton
                      label="Freigeben"
                      title="Zeitplan freigeben?"
                      className="primary"
                      disabled={busy}
                      onConfirm={() => {
                        act(
                          () => call('POST', `${path}${item.id}/enable/`, { enabled: true }),
                          'Zeitplan freigegeben.',
                        )
                      }}
                    >
                      <p>
                        {item.kind === 'broadcast'
                          ? 'Zu jedem Termin legt das System ohne weitere Rückfrage eine echte YouTube-Sendung mit den jetzt gespeicherten Angaben an und beendet sie wieder. Ändern sich Kanal oder YouTube-Angaben, erlischt die Freigabe.'
                          : 'Zu jedem Termin startet und endet ein lokaler Test von selbst.'}
                      </p>
                    </ConfirmButton>
                  )}
                  <button
                    type="button"
                    disabled={busy || !profile.allowed.configure}
                    onClick={() => {
                      setEditing(item)
                    }}
                  >
                    Bearbeiten
                  </button>
                  <ConfirmButton
                    label="Löschen"
                    title="Zeitplan löschen?"
                    disabled={busy || !profile.allowed.configure}
                    onConfirm={() => {
                      act(() => call('DELETE', `${path}${item.id}/`), 'Zeitplan gelöscht.')
                    }}
                  >
                    <p>Künftige Termine entfallen. Eine laufende Sitzung bleibt bestehen.</p>
                  </ConfirmButton>
                </div>
              </Panel>
            ))}
          </>
        )}
      </Loaded>
      {editing ? (
        <ScheduleForm
          key={editing === 'new' ? 'new' : editing.id}
          path={path}
          schedule={editing === 'new' ? null : editing}
          allowed={allowed}
          onClose={() => {
            setEditing(null)
            schedules.reload()
          }}
        />
      ) : (
        profile.allowed.configure && (
          <button
            type="button"
            onClick={() => {
              setEditing('new')
            }}
          >
            Zeitplan anlegen
          </button>
        )
      )}
    </>
  )
}

function ScheduleForm({
  path,
  schedule,
  allowed,
  onClose,
}: {
  path: string
  schedule: Schedule | null
  allowed: (kind: RunKind) => boolean
  onClose: () => void
}) {
  const { run, busy, feedback } = useAction()
  const [kind, setKind] = useState<RunKind>(schedule?.kind ?? 'local_test')
  const [weekly, setWeekly] = useState(schedule ? schedule.weekdays.length > 0 : false)
  const [weekdays, setWeekdays] = useState<number[]>(schedule?.weekdays ?? [])
  return (
    <Panel title={schedule ? 'Zeitplan bearbeiten' : 'Neuer Zeitplan'}>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          const body = {
            name: form.get('name'),
            kind,
            date: weekly ? null : form.get('date'),
            weekdays: weekly ? weekdays : [],
            start_time: form.get('start_time'),
            duration_minutes: Number(form.get('duration_minutes')),
          }
          void run(() =>
            schedule ? call('PUT', `${path}${schedule.id}/`, body) : call('POST', path, body),
          ).then((ok) => {
            if (ok) onClose()
          })
        }}
      >
        <div className="cc-grid">
          <Field label="Name">
            <input name="name" required maxLength={100} defaultValue={schedule?.name} />
          </Field>
          <Field label="Art">
            <select
              value={kind}
              onChange={(event) => {
                setKind(event.target.value as RunKind)
              }}
            >
              {(['local_test', 'broadcast'] as const).map((value) => (
                <option key={value} value={value} disabled={!allowed(value)}>
                  {KIND[value]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Wiederholung">
            <select
              value={weekly ? 'weekly' : 'once'}
              onChange={(event) => {
                setWeekly(event.target.value === 'weekly')
              }}
            >
              <option value="once">einmalig</option>
              <option value="weekly">wöchentlich</option>
            </select>
          </Field>
          {weekly ? (
            <fieldset className="cc-choice">
              <legend>Wochentage</legend>
              {DAYS.map((name, day) => (
                <label key={name}>
                  <input
                    type="checkbox"
                    checked={weekdays.includes(day)}
                    onChange={(event) => {
                      setWeekdays(
                        event.target.checked
                          ? [...weekdays, day]
                          : weekdays.filter((item) => item !== day),
                      )
                    }}
                  />{' '}
                  {name}
                </label>
              ))}
            </fieldset>
          ) : (
            <Field label="Datum">
              <input type="date" name="date" required defaultValue={schedule?.date ?? ''} />
            </Field>
          )}
          <Field label="Beginn (deutsche Zeit)">
            <input type="time" name="start_time" required defaultValue={schedule?.start_time} />
          </Field>
          <Field label="Dauer (min)">
            <input
              type="number"
              name="duration_minutes"
              required
              min={1}
              max={10080}
              defaultValue={schedule?.duration_minutes ?? 60}
            />
          </Field>
        </div>
        <p className="cc-soft">
          Ein neuer oder geänderter Zeitplan wirkt erst nach ausdrücklicher Freigabe.
        </p>
        {feedback}
        <div className="cc-actions">
          <button className="primary" disabled={busy}>
            Speichern
          </button>
          <button type="button" onClick={onClose}>
            Abbrechen
          </button>
        </div>
      </form>
    </Panel>
  )
}
