import { readFileSync } from 'node:fs'

import { type Page, expect } from '@playwright/test'

/**
 * TEST FIXTURE: real Valhalla routes for Salt Lake City → Denver with SYNTHETIC
 * weather (see backend/scripts/generate_e2e_fixture.py). Used only in tests.
 */
export function loadFixture(): Record<string, any> {
  return JSON.parse(readFileSync(new URL('./fixtures/analysis.json', import.meta.url), 'utf8'))
}

/** "Now" for every test: an hour before the fixture's departure (08:00 MST, Dec 14 2026). */
export const NOW = new Date('2026-12-14T14:00:00Z')

const BLANK_TILE = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/6XGMYAAAAAASUVORK5CYII=',
  'base64',
)

export interface PageMonitor {
  consoleErrors: string[]
  analyzeRequests: Array<Record<string, unknown>>
  apiRequests: string[]
}

/**
 * Pins the clock, serves blank map tiles, mocks the health endpoint and records
 * console errors and API traffic. Analysis responses are set per test.
 */
export async function preparePage(page: Page): Promise<PageMonitor> {
  const monitor: PageMonitor = { consoleErrors: [], analyzeRequests: [], apiRequests: [] }
  page.on('console', (message) => {
    if (message.type() === 'error') monitor.consoleErrors.push(message.text())
  })
  page.on('pageerror', (error) => monitor.consoleErrors.push(error.message))
  page.on('request', (request) => {
    const url = new URL(request.url())
    if (url.pathname.startsWith('/api/')) monitor.apiRequests.push(`${request.method()} ${url.pathname}`)
    if (url.pathname === '/api/v1/routes/analyze/') monitor.analyzeRequests.push(request.postDataJSON())
  })

  await page.clock.setFixedTime(NOW)
  await page.route('https://tile.openstreetmap.org/**', (route) =>
    route.fulfill({ status: 200, contentType: 'image/png', body: BLANK_TILE }),
  )
  await page.route('**/api/v1/health/', (route) =>
    route.fulfill({
      json: { status: 'ok', service: 'weather-aware-truck-routing', version: '1.0.0', time: NOW.toISOString() },
    }),
  )
  return monitor
}

export async function mockAnalysis(
  page: Page,
  ...responses: Array<{ status: number; body: unknown; delayMs?: number }>
): Promise<void> {
  let call = 0
  await page.route('**/api/v1/routes/analyze/', async (route) => {
    const response = responses[Math.min(call, responses.length - 1)]
    call += 1
    if (response.delayMs) await new Promise((resolve) => setTimeout(resolve, response.delayMs))
    await route.fulfill({ status: response.status, json: response.body })
  })
}

export async function fillTrip(page: Page, overrides: { origin?: string; destination?: string; load?: string } = {}) {
  await page.getByLabel('Origin', { exact: true }).fill(overrides.origin ?? 'Salt Lake City, UT')
  await page.getByLabel('Destination', { exact: true }).fill(overrides.destination ?? 'Denver, CO')
  await page.getByLabel('Origin timezone').selectOption('America/Denver')
  await page.getByLabel('Departure (local)').fill('2026-12-14T08:00')
  await page.getByLabel('Load weight').fill(overrides.load ?? '35000')
}

export async function expectNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(1)
}
