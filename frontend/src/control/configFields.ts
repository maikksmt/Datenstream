import type { Effect } from './api'

export type Kind =
  'text' | 'textarea' | 'number' | 'switch' | 'select' | 'waters' | 'stations' | 'bounds'

export interface FieldSpec {
  key: string
  label: string
  kind: Kind
  hint?: string
  unit?: string
  min?: number
  max?: number
  choices?: [string | number, string][]
}

export const EFFECT_TEXT: Record<Effect, string> = {
  immediate: 'wirkt sofort',
  renderer_restart: 'wirkt nach Encoder-Neustart',
  new_broadcast: 'wirkt ab der nächsten Sendung',
}

/** Beschriftung der Einstellungen. Grenzen und Vorgaben prüft allein der Server. */
export const GROUPS: { key: string; title: string; fields: FieldSpec[] }[] = [
  {
    key: 'display',
    title: 'Darstellung',
    fields: [
      { key: 'title', label: 'Titel im Bild', kind: 'text', max: 40 },
      { key: 'subtitle', label: 'Untertitel', kind: 'text', max: 80 },
      {
        key: 'layout',
        label: 'Anordnung',
        kind: 'select',
        choices: [
          ['map_left', 'Karte links'],
          ['map_right', 'Karte rechts'],
        ],
      },
      { key: 'show_kpis', label: 'Kennzahlen zeigen', kind: 'switch' },
      { key: 'show_rankings', label: 'Ranglisten zeigen', kind: 'switch' },
      { key: 'show_focus', label: 'Fokusstation zeigen', kind: 'switch' },
      { key: 'show_legend', label: 'Legende zeigen', kind: 'switch' },
      {
        key: 'timezone',
        label: 'Zeitzone im Bild',
        kind: 'select',
        choices: [
          ['Europe/Berlin', 'Deutsche Zeit'],
          ['UTC', 'UTC'],
        ],
      },
      {
        key: 'source_note',
        label: 'Zusatz zur Quellenangabe',
        kind: 'text',
        max: 120,
        hint: 'Ergänzt die feste Quellenangabe, ersetzt sie nicht.',
      },
    ],
  },
  {
    key: 'module',
    title: 'Daten und Karte',
    fields: [
      { key: 'waters', label: 'Gewässer', kind: 'waters', hint: 'Ohne Auswahl gelten alle.' },
      {
        key: 'station_ids',
        label: 'Nur bestimmte Stationen',
        kind: 'stations',
        hint: 'Ohne Auswahl gelten alle Stationen der gewählten Gewässer.',
      },
      { key: 'include_tidal', label: 'Tidebeeinflusste Pegel einbeziehen', kind: 'switch' },
      { key: 'bounds', label: 'Kartenausschnitt', kind: 'bounds' },
      {
        key: 'focus_ids',
        label: 'Fokusstationen',
        kind: 'stations',
        hint: 'In dieser Reihenfolge; ohne Auswahl wählt das System.',
      },
      {
        key: 'focus_seconds',
        label: 'Wechsel der Fokusstation',
        kind: 'number',
        unit: 's',
        min: 10,
        max: 600,
      },
      { key: 'ranking_size', label: 'Einträge je Rangliste', kind: 'number', min: 1, max: 10 },
      { key: 'show_tidal_ranking', label: 'Eigene Rangliste für Tidepegel', kind: 'switch' },
    ],
  },
  {
    key: 'video',
    title: 'Video',
    fields: [
      {
        key: 'resolution',
        label: 'Auflösung',
        kind: 'select',
        choices: [
          ['1920x1080', '1920 × 1080'],
          ['1280x720', '1280 × 720'],
        ],
      },
      {
        key: 'fps',
        label: 'Bilder je Sekunde',
        kind: 'select',
        choices: [
          [30, '30'],
          [25, '25'],
        ],
      },
      {
        key: 'preset',
        label: 'Kompression',
        kind: 'select',
        hint: 'Sparsamer bedeutet weniger CPU-Last bei gröberem Bild.',
        choices: [
          ['veryfast', 'bessere Kompression'],
          ['superfast', 'ausgewogen'],
          ['ultrafast', 'sparsam'],
        ],
      },
      {
        key: 'bitrate_kbps',
        label: 'Videobitrate',
        kind: 'number',
        unit: 'kbit/s',
        min: 3000,
        max: 14000,
      },
    ],
  },
  {
    key: 'recovery',
    title: 'Wiederanlauf',
    fields: [
      {
        key: 'encoder_restarts',
        label: 'Erlaubte Neustarts je Stunde',
        kind: 'number',
        min: 0,
        max: 20,
        hint: 'Mit Wartezeiten von 5 Sekunden bis 5 Minuten. Danach gilt die Sitzung als gestört.',
      },
      {
        key: 'resume_after_interruption',
        label: 'Dauerbetrieb: nach Ausfall fortsetzen',
        kind: 'switch',
        hint: 'Setzt die Sitzung nach einem Ausfall des Runners oder Servers fort. Ein bewusster Stop bleibt bestehen.',
      },
      {
        key: 'replace_lost_broadcast',
        label: 'Verlorene Livesendung ersetzen',
        kind: 'switch',
        hint: 'Endet eine Livesendung unerwartet, auch über YouTube Studio, wird ohne Rückfrage eine neue angelegt und live geschaltet. Höchstens dreimal in 24 Stunden.',
      },
    ],
  },
  {
    key: 'maintenance',
    title: 'Wartungsbild',
    fields: [
      { key: 'title', label: 'Überschrift', kind: 'text', max: 60 },
      { key: 'text', label: 'Text', kind: 'text', max: 200 },
    ],
  },
  {
    key: 'limits',
    title: 'Laufzeit',
    fields: [
      {
        key: 'test_minutes',
        label: 'Lokaler Test höchstens',
        kind: 'number',
        unit: 'min',
        min: 1,
        max: 240,
      },
      {
        key: 'max_hours',
        label: 'Sendung höchstens',
        kind: 'number',
        unit: 'h',
        min: 0,
        max: 720,
        hint: '0 bedeutet ohne Zeitlimit.',
      },
    ],
  },
  {
    key: 'broadcast',
    title: 'YouTube-Angaben',
    fields: [
      { key: 'title', label: 'Titel der Sendung', kind: 'text', max: 100 },
      { key: 'description', label: 'Beschreibung', kind: 'textarea', max: 4900 },
      {
        key: 'privacy',
        label: 'Sichtbarkeit',
        kind: 'select',
        choices: [
          ['private', 'privat'],
          ['unlisted', 'nicht gelistet'],
          ['public', 'öffentlich'],
        ],
      },
      { key: 'made_for_kids', label: 'Speziell für Kinder', kind: 'switch' },
      {
        key: 'monitor_stream',
        label: 'Vorschau vor dem Livegang',
        kind: 'switch',
        hint: 'YouTube zeigt das Bild zuerst nur in Studio.',
      },
      {
        key: 'auto_go_live',
        label: 'Automatisch live schalten',
        kind: 'switch',
        hint: 'Ohne weitere Bestätigung, sobald YouTube Video empfängt.',
      },
      {
        key: 'latency',
        label: 'Verzögerung',
        kind: 'select',
        choices: [
          ['normal', 'normal'],
          ['low', 'niedrig'],
        ],
      },
      { key: 'dvr', label: 'Zurückspulen erlauben', kind: 'switch' },
    ],
  },
]

export type Values = Record<string, Record<string, unknown>>

export function withValue(values: Values, group: string, key: string, value: unknown): Values {
  return { ...values, [group]: { ...values[group], [key]: value } }
}

/** Entfernt eine Abweichung; leere Gruppen verschwinden mit. */
export function withoutValue(values: Values, group: string, key: string): Values {
  const rest = Object.fromEntries(Object.entries(values[group] ?? {}).filter(([k]) => k !== key))
  const others = Object.fromEntries(Object.entries(values).filter(([k]) => k !== group))
  return Object.keys(rest).length > 0 ? { ...others, [group]: rest } : others
}
