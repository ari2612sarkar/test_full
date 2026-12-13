import { expect, test } from '@playwright/test'

import { expectNoHorizontalOverflow, fillTrip, loadFixture, mockAnalysis, preparePage } from './support'

test.describe('route analysis', () => {
  test('validates the form before calling the API @responsive', async ({ page }) => {
    const monitor = await preparePage(page)
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'How the analysis works' })).toBeVisible()

    await page.getByRole('button', { name: 'Analyze routes' }).click()
    await expect(page.getByText('Enter an origin (city, address, or "lat, lon").')).toBeVisible()
    await expect(page.getByText('Enter a destination (city, address, or "lat, lon").')).toBeVisible()

    await fillTrip(page, { load: '120000' })
    await page.getByRole('button', { name: 'Analyze routes' }).click()
    await expect(page.getByText('Load weight must be at most 100,000 lb.')).toBeVisible()

    expect(monitor.analyzeRequests).toHaveLength(0)
    await expectNoHorizontalOverflow(page)
    expect(monitor.consoleErrors).toEqual([])
  })

  test('analyzes a trip and recommends the safest route @responsive', async ({ page }) => {
    const monitor = await preparePage(page)
    await mockAnalysis(page, { status: 200, body: loadFixture(), delayMs: 600 })
    await page.goto('/')

    await fillTrip(page)
    // The radios are visually hidden inside segmented-control labels, so click what a user sees.
    await page.locator('label', { hasText: '10 mi' }).click()
    await expect(page.getByRole('radio', { name: '10 mi' })).toBeChecked()
    await page.locator('label', { hasText: '25 mi' }).click()
    await expect(page.getByRole('radio', { name: '25 mi' })).toBeChecked()
    await page.getByRole('button', { name: 'Analyze routes' }).click()

    await expect(page.getByRole('button', { name: 'Analyzing routes…' })).toBeDisabled()

    const recommendation = page.getByRole('region', { name: 'Recommendation' })
    await expect(recommendation).toContainText('Route B')
    await expect(recommendation).toContainText('No Travel miles: 0.0 mi — fewer than Route A (50.0 mi); tied with Route C.')
    await expect(recommendation).toContainText('High miles: 112.5 mi — fewer than Route C (187.5 mi).')

    await expect(page.getByRole('button', { name: /^Route [ABC], / })).toHaveCount(3)
    await expect(page.getByRole('button', { name: /^Route B, recommended, / })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByRole('img', { name: /Risk profile of Route A/ })).toBeVisible()
    await expect(page.getByText('3 of 3 routes returned')).toBeVisible()

    const checkpoints = page.getByRole('region', { name: 'Checkpoints' })
    await expect(checkpoints).toContainText('Route B checkpoints')
    await expect(checkpoints).toContainText('times in America/Denver')
    await expect(checkpoints.locator('tbody tr')).toHaveCount(21)

    expect(monitor.analyzeRequests).toEqual([
      {
        origin: 'Salt Lake City, UT',
        destination: 'Denver, CO',
        departure_datetime: '2026-12-14T08:00',
        timezone: 'America/Denver',
        load_weight_lb: 35000,
        sampling_interval_miles: 25,
      },
    ])
    await expectNoHorizontalOverflow(page)
    expect(monitor.consoleErrors).toEqual([])
  })

  test('selects routes and inspects a load-adjusted checkpoint', async ({ page }) => {
    await preparePage(page)
    await mockAnalysis(page, { status: 200, body: loadFixture() })
    await page.goto('/')
    await fillTrip(page)
    await page.getByRole('button', { name: 'Analyze routes' }).click()

    await page.getByRole('button', { name: /^Route A, / }).click()
    await expect(page.getByRole('button', { name: /^Route A, / })).toHaveAttribute('aria-pressed', 'true')
    const checkpoints = page.getByRole('region', { name: 'Checkpoints' })
    await expect(checkpoints).toContainText('Route A checkpoints')

    await checkpoints.locator('tbody tr').nth(14).click()
    const detail = page.getByRole('region', { name: 'Checkpoint details' })
    await expect(detail).toContainText('Mile 350.0')
    await expect(detail).toContainText('48.1 mph')
    await expect(detail).toContainText('Load rule applied: Wind 45 to < 55 mph with load over 30,000 lb: No Travel.')
    await expect(detail.getByText('Forecast available')).toBeVisible()

    await detail.getByRole('button', { name: 'Next' }).click()
    await expect(detail).toContainText('Mile 375.0')
    await detail.getByRole('button', { name: 'Close checkpoint details' }).click()
    await expect(detail).toBeHidden()
  })

  test('moves through forecast hours without new requests', async ({ page }) => {
    const monitor = await preparePage(page)
    await mockAnalysis(page, { status: 200, body: loadFixture() })
    await page.goto('/')
    await fillTrip(page)
    await page.getByRole('button', { name: 'Analyze routes' }).click()
    await expect(page.getByRole('region', { name: 'Recommendation' })).toContainText('Route B')
    const requestsAfterAnalysis = monitor.apiRequests.length

    const slider = page.getByLabel(/Forecast: departure \+\d+ h/)
    await expect(slider).toHaveValue('0')
    await expect(page.getByText('Mon, Dec 14, 8:00 AM MST', { exact: true })).toBeVisible()

    for (const hour of ['3', '9', '14']) await slider.fill(hour)
    await expect(page.getByText('Forecast: departure +14 h')).toBeVisible()
    await expect(page.getByText('Mon, Dec 14, 10:00 PM MST', { exact: true })).toBeVisible()
    await expect(page.getByText('Route B: arrived at destination')).toBeVisible()

    await page.getByRole('button', { name: 'Snow', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Snow', exact: true })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByText('Snowfall intensity').first()).toBeVisible()

    await slider.press('End')
    await expect(page.getByText('Forecast: departure +48 h')).toBeVisible()

    expect(monitor.apiRequests.slice(requestsAfterAnalysis).filter((request: string) => request.includes('/routes/'))).toEqual([])
    expect(monitor.consoleErrors).toEqual([])
  })

  test('recovers from a provider outage with Retry @responsive', async ({ page }) => {
    const monitor = await preparePage(page)
    await mockAnalysis(
      page,
      {
        status: 503,
        body: {
          error: { code: 'provider_unavailable', message: 'The routing service is temporarily unavailable. Please try again.' },
        },
      },
      { status: 200, body: loadFixture() },
    )
    await page.goto('/')
    await fillTrip(page)
    await page.getByRole('button', { name: 'Analyze routes' }).click()

    const alert = page.getByRole('alert')
    await expect(alert).toContainText('A data provider is unavailable')
    await expect(alert).toContainText('The routing service is temporarily unavailable.')
    await alert.getByRole('button', { name: 'Retry analysis' }).click()

    await expect(page.getByRole('region', { name: 'Recommendation' })).toContainText('Route B')
    await expect(alert).toBeHidden()
    expect(monitor.analyzeRequests).toHaveLength(2)
    // The 503 is the mocked outage under test; nothing else may log an error.
    expect(monitor.consoleErrors.filter((error: string) => !error.includes('503'))).toEqual([])
  })

  test('shows an unknown location next to the field', async ({ page }) => {
    await preparePage(page)
    await mockAnalysis(page, {
      status: 422,
      body: { error: { code: 'location_not_found', message: 'No location matched "Atlantis".', field: 'origin' } },
    })
    await page.goto('/')
    await fillTrip(page, { origin: 'Atlantis' })
    await page.getByRole('button', { name: 'Analyze routes' }).click()

    await expect(page.getByRole('alert')).toContainText('No route could be planned')
    await expect(page.getByRole('alert').getByRole('button', { name: 'Retry analysis' })).toHaveCount(0)
    await expect(page.locator('#origin-error')).toHaveText('No location matched "Atlantis".')
    await expect(page.getByLabel('Origin', { exact: true })).toHaveAttribute('aria-invalid', 'true')
  })

  test('never presents missing weather as Low risk', async ({ page }) => {
    await preparePage(page)
    await mockAnalysis(page, { status: 200, body: weatherOutageFixture() })
    await page.goto('/')
    await fillTrip(page)
    await page.getByRole('button', { name: 'Analyze routes' }).click()

    await expect(page.getByRole('region', { name: 'Recommendation' })).toContainText('No recommendation available')
    const notices = page.getByRole('list', { name: 'Analysis notices' })
    await expect(notices).toContainText(
      'Weather data could not be retrieved. The weather provider returned an error.',
    )
    // Shown once, in the recommendation card, rather than repeated as a notice.
    await expect(notices).not.toContainText('no recommendation can be made')
    await expect(page.getByText(/rank \d/)).toHaveCount(0)
    const rows = page.getByRole('region', { name: 'Checkpoints' }).locator('tbody tr')
    await expect(rows.first()).toContainText('Unknown')
    await expect(rows.first()).toContainText('Unavailable')
    await expect(page.getByRole('region', { name: 'Checkpoints' }).getByText('Low', { exact: true })).toHaveCount(0)
    await expect(page.getByText('No forecast data is available for this hour; affected areas are hatched.')).toBeVisible()
  })
})

/** The fixture as the API returns it when the weather provider fails for every point. */
function weatherOutageFixture() {
  const data = loadFixture()
  const unknown = 'UNKNOWN'
  for (const route of data.routes) {
    for (const checkpoint of route.checkpoints) {
      Object.assign(checkpoint.weather, {
        status: 'unavailable',
        unavailable_reason: 'provider_error',
        unavailable_message: 'The weather provider returned an error.',
        wind_speed_mph: null,
        rain_in_per_hr: null,
        snow_in_per_hr: null,
      })
      checkpoint.risk = {
        level: unknown,
        weather_level: unknown,
        wind_level: unknown,
        load_adjusted_wind_level: unknown,
        rain_level: unknown,
        snow_level: unknown,
        load_rule: null,
        drivers: [],
      }
    }
    const total = route.distance_miles
    route.risk_summary = {
      overall_level: unknown,
      miles_by_level: { LOW: 0, MODERATE: 0, HIGH: 0, SEVERE: 0, NO_TRAVEL: 0, UNKNOWN: total },
      average_risk_score: null,
      weather_coverage_ratio: 0,
    }
  }
  data.recommended_route_id = null
  data.recommendation = { ...data.recommendation, status: 'insufficient_data', recommended_route_id: null, reasons: [] }
  for (const key of ['risk', 'wind_speed_mph', 'rain_in_per_hr', 'snow_in_per_hr']) {
    data.heatmap[key] = data.heatmap[key].map((row: unknown[]) => row.map(() => null))
  }
  data.heatmap.hours_with_data = []
  data.warnings = [
    // Messages as produced by backend/routing/services/presenters.py.
    {
      code: 'weather_unavailable',
      message:
        'Weather data could not be retrieved. The weather provider returned an error. Risk cannot be assessed; please retry.',
      route_id: null,
    },
    {
      code: 'recommendation_unavailable',
      message: 'No route has forecast data, so no recommendation can be made.',
      route_id: null,
    },
  ]
  return data
}
