import { defineConfig, devices } from '@playwright/test'

/** Läuft gegen den Demo-Stack (`make demo-up`), nie gegen Livedaten. */
export default defineConfig({
  testDir: 'e2e',
  timeout: 45_000,
  forbidOnly: Boolean(process.env.CI),
  fullyParallel: true,
  retries: 0,
  workers: 2,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    ...devices['Desktop Chrome'],
    baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8081',
    locale: 'en-US', // Deutsche Ausgabe darf nicht von der Browsersprache abhängen.
    timezoneId: 'America/New_York',
    screenshot: 'only-on-failure',
    launchOptions: {
      // Nur setzen, wenn ein bereits vorhandener Browser verwendet werden soll.
      ...(process.env.E2E_CHROMIUM ? { executablePath: process.env.E2E_CHROMIUM } : {}),
      args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
    },
  },
})
