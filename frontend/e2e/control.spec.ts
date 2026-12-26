import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

/*
 * Control Center gegen den Demo-Stack mit echtem Runner, lokalem Testziel und
 * YouTube-Simulator. Das Konto legt `make e2e` an. Kein Zugriff auf Google.
 */
const USER = process.env.E2E_CONTROL_USER ?? ''
const PASSWORD = process.env.E2E_CONTROL_PASSWORD ?? ''
const GERMANY = '/control/profiles/5d8f0a52-6c0b-4c55-9d5b-0b6c5a5d0001/'
const SECOND = '/control/profiles/5d8f0a52-6c0b-4c55-9d5b-0b6c5a5d0002/'
const PHONE = { width: 393, height: 660 }

test.skip(!USER || !PASSWORD, 'E2E_CONTROL_USER und E2E_CONTROL_PASSWORD fehlen')
// Die Tests teilen sich Profile und Encoderplätze.
test.describe.configure({ mode: 'serial' })

async function login(page: Page, path = '/control/') {
  await page.goto(path)
  await page.getByLabel('Benutzername').fill(USER)
  await page.getByLabel('Passwort').fill(PASSWORD)
  await page.getByRole('button', { name: 'Anmelden' }).click()
  await expect(page.getByRole('button', { name: 'Not-Aus' })).toBeVisible()
}

const badge = (page: Page, text: string) =>
  page.locator('.cc-badge').filter({ hasText: new RegExp(` ${text}$`) })

async function confirm(page: Page, button: string) {
  await page.getByRole('dialog').getByRole('button', { name: button }).click()
}

async function stopRunning(page: Page, button: string) {
  await page.getByRole('button', { name: button }).click()
  await confirm(page, button)
  await expect(page.getByRole('heading', { name: 'Letzte Sitzung' })).toBeVisible({
    timeout: 40_000,
  })
}

test('ohne Anmeldung bleiben Oberfläche und API verschlossen', async ({ page, request }) => {
  expect((await request.get('/api/control/overview/')).status()).toBe(401)
  await page.goto(GERMANY)
  await expect(page.getByRole('button', { name: 'Anmelden' })).toBeVisible()
  await page.getByLabel('Benutzername').fill('niemand')
  await page.getByLabel('Passwort').fill('falsch-falsch')
  await page.getByRole('button', { name: 'Anmelden' }).click()
  await expect(page.getByRole('alert')).toContainText('falsch')
})

test('alle Seiten passen auf das iPhone', async ({ page }) => {
  await page.setViewportSize(PHONE)
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await login(page)
  await page.getByRole('button', { name: 'Menü' }).click()
  await page.getByRole('link', { name: 'System', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'System', level: 1 })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Einrichtung' })).toBeHidden()
  const paths = ['', 'profiles/', 'defaults/', 'sources/', 'system/', 'retention/', 'youtube/']
  const tabs = ['', 'config/', 'schedules/', 'runs/', 'access/'].map((tab) => SECOND + tab)
  for (const path of [
    ...[...paths, 'audit/', 'setup/'].map((name) => `/control/${name}`),
    ...tabs,
  ]) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByText('Wird geladen …')).toHaveCount(0)
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow, path).toBeLessThanOrEqual(0)
  }
  expect(errors).toEqual([])
})

test('Konfiguration wird geprüft, versioniert und in der Vorschau sichtbar', async ({ page }) => {
  await login(page, `${SECOND}config/`)
  const title = page.getByLabel('Titel im Bild')
  const before = await title.inputValue()
  await page.getByLabel('Westen').fill('12')
  await page.getByRole('button', { name: 'Speichern' }).click()
  await expect(page.getByText('west < ost').first()).toBeVisible()
  await page.getByRole('button', { name: 'Verwerfen' }).click()

  await title.fill('Titel aus dem Browsertest')
  await page.getByRole('button', { name: 'Speichern' }).click()
  await expect(page.getByText(/Als Version \d+ gespeichert/)).toBeVisible()
  await expect(
    page.frameLocator('iframe').getByText('Titel aus dem Browsertest').first(),
  ).toBeVisible({ timeout: 20_000 })

  await page.getByRole('button', { name: 'Zurückholen' }).first().click()
  await confirm(page, 'Zurückholen')
  await expect(title).toHaveValue(before)
})

test('lokaler Test sendet echtes Video und wird geprüft', async ({ page }) => {
  test.setTimeout(150_000)
  await page.setViewportSize(PHONE)
  await login(page, GERMANY)
  await page.getByRole('button', { name: 'Lokalen Test starten' }).click()
  await expect(badge(page, 'sendet Video')).toBeVisible({ timeout: 60_000 })
  const image = page.getByAltText('Standbild des laufenden Streams')
  await expect(image).toBeVisible({ timeout: 20_000 })
  await expect
    .poll(() => image.evaluate((node: HTMLImageElement) => node.naturalWidth), { timeout: 20_000 })
    .toBeGreaterThan(600)
  await page.waitForTimeout(6000) // genug Material für die Prüfung der Aufnahme
  await stopRunning(page, 'Test beenden')
  await expect(badge(page, 'Bild und Ton in Ordnung')).toBeVisible({ timeout: 20_000 })
})

test('YouTube-Ablauf gegen den Simulator', async ({ page }) => {
  test.setTimeout(240_000)
  await login(page, '/control/youtube/')
  await expect(page.getByText('Nichts erreicht YouTube')).toBeVisible()
  await page.getByRole('button', { name: /^Kanal (verbinden|neu)/ }).click()
  await expect(page.getByText('Der Kanal ist verbunden')).toBeVisible()
  await expect(badge(page, 'nicht abgewiesen')).toBeVisible()

  // Neue Autorisierung setzt die Sendesperre; bis zur Freigabe ist kein Start möglich.
  await page.goto(GERMANY)
  await page.getByLabel('YouTube-Sendung').check()
  await page
    .getByLabel('YouTube-Kanal')
    .selectOption({ label: 'YouTube: Testkanal (kein echtes YouTube)' })
  await expect(page.getByText('Die Sendesperre für diesen Kanal ist aktiv.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Sendung starten' })).toBeDisabled()

  await page.goto('/control/youtube/')
  await page.getByRole('button', { name: 'Sendesperre aufheben' }).click()
  await confirm(page, 'Sendesperre aufheben')
  await expect(page.getByText('Es wurde nichts gestartet')).toBeVisible()

  await page.goto(GERMANY)
  await page.getByLabel('YouTube-Sendung').check()
  await page.getByRole('button', { name: 'Sendung starten' }).click()
  await expect(page.getByRole('dialog')).toContainText('privat')
  await confirm(page, 'Sendung starten')
  await expect(badge(page, 'Vorschau').last()).toBeVisible({ timeout: 90_000 })
  await expect(page.getByText('empfängt Video')).toBeVisible()
  await expect(badge(page, 'live')).toHaveCount(0)

  await page.getByRole('button', { name: 'Live schalten' }).click()
  await confirm(page, 'Live schalten')
  await expect(badge(page, 'live').last()).toBeVisible({ timeout: 60_000 })

  // Der Encoder pausiert, die Sendung selbst bleibt dabei bestehen.
  const broadcast = await page.locator('code').first().textContent()
  await page.getByRole('button', { name: 'Encoder anhalten' }).click()
  await confirm(page, 'Encoder anhalten')
  await expect(badge(page, 'Encoder angehalten, Sendung offen')).toBeVisible({ timeout: 20_000 })
  await page.getByRole('button', { name: 'Encoder fortsetzen' }).click()
  await expect(badge(page, 'LIVE')).toBeVisible({ timeout: 90_000 })
  await expect(page.locator('code').first()).toHaveText(broadcast ?? '')

  await stopRunning(page, 'Sendung endgültig beenden')
  await expect(page.getByText('YouTube: auf YouTube beendet')).toBeVisible({ timeout: 40_000 })
  await page.goto('/control/youtube/')
  await page.getByRole('button', { name: 'Sendesperre aktivieren' }).click()
  await expect(page.getByText('Sendesperre aktiviert.')).toBeVisible()
})
