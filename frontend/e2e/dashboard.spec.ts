import { type Page, type Route, expect, test } from '@playwright/test'
import type { Dashboard, FeatureCollection } from '../src/api/types'

const STREAM = '/dashboards/pegel/?mode=stream'
const OPERATE = '/dashboards/pegel/'
const DASHBOARD_API = '**/api/v1/hydrology/dashboard/'
const FULL_HD = { width: 1920, height: 1080 }

/** Sammelt Fehler und fremde Hosts; am Ende jedes Tests geprüft. */
function watch(page: Page) {
  const problems: string[] = []
  page.on('console', (message) => {
    if (message.type() === 'error') problems.push(message.text())
  })
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('request', (request) => {
    const url = new URL(request.url())
    const own = url.host === new URL(page.url()).host || page.url() === 'about:blank'
    if (url.protocol.startsWith('http') && !own) problems.push(`Fremder Host: ${url.host}`)
  })
  return problems
}

/** Verändert die echte Demo-Antwort, statt eine eigene zu erfinden. */
async function patch(page: Page, change: (dashboard: Dashboard) => void) {
  await page.route(DASHBOARD_API, async (route: Route) => {
    const response = await route.fetch()
    const body = (await response.json()) as Dashboard
    change(body)
    await route.fulfill({ response, json: body })
  })
}

const mapReady = (page: Page) =>
  expect(page.locator('.map-canvas')).toHaveAttribute('data-ready', 'true', { timeout: 20_000 })

/** Kein Scrollen und kein abgeschnittener Text in den Panels. */
async function expectNoClipping(page: Page) {
  const clipped = await page.evaluate(() => {
    const root = document.documentElement
    const found: string[] = []
    if (root.scrollWidth > window.innerWidth) found.push('Seite zu breit')
    if (root.scrollHeight > window.innerHeight) found.push('Seite zu hoch')
    for (const element of document.querySelectorAll(
      '.header, .header p, .panel, .panel h2, .panel p, .panel li, .panel strong, .legend, .footer, .footer p',
    )) {
      // Bewusst mit „…“ gekürzter Text ist kein Layoutfehler.
      if (getComputedStyle(element).textOverflow === 'ellipsis') continue
      const { scrollWidth, clientWidth, scrollHeight, clientHeight } = element
      if (clientWidth && (scrollWidth > clientWidth + 1 || scrollHeight > clientHeight + 2)) {
        found.push(`${element.className || element.tagName}: ${element.textContent.slice(0, 40)}`)
      }
    }
    return found
  })
  expect(clipped).toEqual([])
}

for (const viewport of [FULL_HD, { width: 2560, height: 1440 }]) {
  test(`Streamansicht ${viewport.width}x${viewport.height} ist vollständig sichtbar`, async ({
    page,
  }) => {
    const problems = watch(page)
    await page.setViewportSize(viewport)
    await page.goto(STREAM)
    await mapReady(page)
    await expect(page.getByText('DEMO: fiktive Daten, keine Messwerte')).toBeVisible()
    await expect(page.locator('.map-canvas')).toHaveAttribute('data-stations', '26')
    await expect(page.locator('.chart canvas').first()).toBeVisible()
    await expect(page.getByText('Keine amtliche Hochwasserwarnung.')).toBeInViewport()
    await expect(page.getByText('letzter erfolgreicher Abruf')).toBeInViewport()
    await expect(page.locator('.clock')).toContainText('Donnerstag, 15. Januar 2026')
    await expect(page.locator('.clock time')).toHaveText(/^13:0\d:\d\d$/)
    await expect(page.locator('button, select')).toHaveCount(0)
    await expectNoClipping(page)
    expect(problems).toEqual([])
  })
}

test('Fokus wechselt und Polls bauen Karte und Seite nicht neu auf', async ({ page }) => {
  const problems = watch(page)
  let polls = 0
  await page.setViewportSize(FULL_HD)
  await patch(page, (body) => {
    polls += 1
    body.refresh_seconds = 1
    body.focus_seconds = 3
  })
  await page.goto(STREAM)
  await mapReady(page)
  const title = page.locator('.focus h2')
  const canvas = await page.locator('.maplibregl-canvas').elementHandle()
  const first = await title.textContent()
  await expect(title).not.toHaveText(first ?? '', { timeout: 6000 })
  const second = await title.textContent()
  await expect(title).not.toHaveText(second ?? '', { timeout: 6000 })
  expect(polls).toBeGreaterThan(3)
  expect(await canvas?.evaluate((element) => element.isConnected)).toBe(true)
  expect(problems).toEqual([])
})

test('Serverausfall: letzter Stand bleibt sichtbar und altert, danach Erholung', async ({
  page,
}) => {
  let down = false
  await page.setViewportSize(FULL_HD)
  await page.route(DASHBOARD_API, async (route) => {
    if (down) return route.fulfill({ status: 503, json: { detail: 'Test' } })
    const response = await route.fetch()
    const body = (await response.json()) as Dashboard
    body.refresh_seconds = 1
    // Kurz vor Ablauf: Werte müssen ohne neue Antwort veralten.
    const soon = new Date(Date.parse(body.server_time) + 6000).toISOString()
    for (const { level } of body.focus) Object.assign(level, { fresh_until: soon })
    await route.fulfill({ response, json: body })
  })
  await page.goto(STREAM)
  await expect(page.locator('.pill')).toContainText('Abruf läuft')
  const value = await page.locator('.focus-value strong').textContent()
  down = true
  await expect(page.locator('.pill')).toContainText('Offline', { timeout: 15_000 })
  await expect(page.locator('.focus-value strong')).toHaveText(value ?? '')
  await expect(page.getByText('! Wert ist veraltet')).toBeVisible({ timeout: 15_000 })
  // Auch Kennzahlen, Legende und Ranglisten dürfen nicht als aktuell erscheinen.
  await expect(page.locator('.kpi', { hasText: 'aktuell' })).toContainText('Stand 13:00 Uhr')
  await expect(page.locator('.legend')).toContainText('Stand 13:00 Uhr')
  await expect(page.locator('.ranking').first()).toContainText('Stand 13:00 Uhr')
  await expectNoClipping(page)
  down = false
  await expect(page.locator('.pill')).toContainText('Abruf läuft', { timeout: 25_000 })
})

test('Fehlender Programmteil: Hinweis und selbstständiges Neuladen', async ({ page }) => {
  await page.route(/PegelDashboard/, (route) => route.abort(), { times: 1 })
  await page.goto(STREAM)
  await expect(page.getByRole('heading', { name: 'Anzeige unterbrochen' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Pegelmonitor' })).toBeVisible({ timeout: 25_000 })
})

test('Server beim Start nicht erreichbar: Hinweis statt leerer Seite', async ({ page }) => {
  await page.route(DASHBOARD_API, (route) => route.abort())
  await page.goto(STREAM)
  await expect(page.getByText('Der Datenserver ist nicht erreichbar').first()).toBeVisible()
  await expect(page.getByText('Keine amtliche Hochwasserwarnung.')).toBeVisible()
})

const STATES: [string, (body: Dashboard) => void, string][] = [
  [
    'initial',
    (body) => {
      body.system_state = 'initial'
      body.counts.total = 0
      body.focus = []
    },
    'Noch keine Messwerte vorhanden',
  ],
  [
    'building',
    (body) => {
      body.system_state = 'building'
      body.history = { expected: 739, ready: 12, complete: false }
      body.rankings.rising = []
      body.rankings.falling = []
    },
    '12 von 739 Reihen',
  ],
  [
    'degraded',
    (body) => {
      body.system_state = 'degraded'
    },
    'Der Abruf bei der Quelle ist gestört',
  ],
]

for (const [name, change, text] of STATES) {
  test(`Systemzustand ${name} ist verständlich und passt in den Stream`, async ({ page }) => {
    const problems = watch(page)
    await page.setViewportSize(FULL_HD)
    await patch(page, change)
    await page.goto(STREAM)
    await expect(page.getByText(text).first()).toBeVisible()
    await mapReady(page)
    await expectNoClipping(page)
    expect(problems).toEqual([])
  })
}

test('Lange Namen, fehlende und gestörte Werte sprengen das Layout nicht', async ({ page }) => {
  await page.setViewportSize(FULL_HD)
  await patch(page, (body) => {
    body.focus = body.focus.slice(0, 1)
    for (const { station } of [...body.focus, ...body.rankings.rising, ...body.rankings.falling]) {
      station.name = 'FRANKFURT OSTHAFEN SCHLEUSE UNTERPEGEL NEU'
      station.water = 'MITTELLANDKANAL-STICHKANAL HILDESHEIM'
    }
    const level = body.focus[0]?.level
    if (level) {
      level.value = null
      level.quality = 'disturbed'
      level.source_comment =
        'Aufgrund technischer Störung zurzeit keine Daten verfügbar, bitte beachten'
    }
  })
  await page.goto(STREAM)
  await expect(page.locator('.focus-value strong')).toHaveText('kein Wert')
  await expect(page.getByText('Aufgrund technischer Störung')).toBeVisible()
  await expectNoClipping(page)
})

test('Ohne WebGL 2 bleiben Zahlen und Verlauf nutzbar', async ({ page }) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (
      this: HTMLCanvasElement,
      ...args: unknown[]
    ) {
      if (args[0] === 'webgl2') return null
      return (original as (...rest: unknown[]) => unknown).apply(this, args)
    } as typeof original
  })
  await page.goto(STREAM)
  await expect(page.getByText('Karte nicht verfügbar')).toBeVisible()
  await expect(page.locator('.chart canvas').first()).toBeVisible()
})

test('Bedienansicht: Station wählen, Tabelle öffnen, Ausschnitt ändern', async ({ page }) => {
  const problems = watch(page)
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto(OPERATE)
  await mapReady(page)
  await page.getByRole('combobox', { name: 'Station' }).selectOption({
    label: 'DEMO HOHENAU (Demofluss Ost)',
  })
  await expect(page.locator('.focus h2')).toHaveText('DEMO HOHENAU')
  await expect(page.locator('.focus')).toContainText('24 h: −19 cm')
  await page.getByText('Verlauf als Tabelle').click()
  await expect(page.locator('.focus tbody tr').first()).toBeVisible()
  await page.getByRole('combobox', { name: 'Kartenausschnitt' }).selectOption('Bayern')
  await page.getByRole('combobox', { name: 'Station' }).selectOption('')
  await page.getByRole('button', { name: 'Wechsel anhalten' }).click()
  await expect(page.getByRole('button', { name: 'Wechsel fortsetzen' })).toBeVisible()
  expect(problems).toEqual([])
})

test('Klick auf einen Marker wählt die Station', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  // Nur eine Station: Der Marker liegt dann eindeutig im Fokusring.
  await page.route('**/stations.geojson**', async (route) => {
    const response = await route.fetch()
    const body = (await response.json()) as FeatureCollection
    body.features = body.features.filter((item) => item.properties.name === 'DEMO TANNBACH')
    await route.fulfill({ response, json: body })
  })
  await page.goto(OPERATE)
  await mapReady(page)
  await page.waitForTimeout(500)
  const box = await page.locator('.maplibregl-canvas').boundingBox()
  if (!box) throw new Error('Karte fehlt')
  // Mercator: Lage im eingepassten Deutschlandausschnitt, Einpassung über die Höhe oder Breite.
  const y = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
  const [west, south, east, north] = [5.87, 47.27, 15.04, 55.06]
  const width = ((east - west) * Math.PI) / 180
  const scale = Math.min((box.width - 48) / width, (box.height - 48) / (y(north) - y(south)))
  await page.mouse.click(
    box.x + box.width / 2 + ((9.93 - (west + east) / 2) * Math.PI * scale) / 180,
    box.y + box.height / 2 - (y(49.8) - (y(north) + y(south)) / 2) * scale,
  )
  await expect(page.locator('.focus h2')).toHaveText('DEMO TANNBACH')
})

test('Schmale Ansicht und Übersicht', async ({ page }) => {
  const problems = watch(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('link', { name: 'Pegelmonitor' }).click()
  await mapReady(page)
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  )
  expect(overflow).toBeLessThanOrEqual(0)
  expect(problems).toEqual([])
  await page.goto('/dashboards/unbekannt/')
  await expect(page.getByRole('heading', { name: 'Seite nicht gefunden' })).toBeVisible()
})
