import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, analyzeRoutes, toApiError } from './apiClient'

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const body = {
  origin: 'Chicago, IL',
  destination: 'New York, NY',
  departure_datetime: '2026-12-14T08:00',
  timezone: 'America/Chicago',
  load_weight_lb: 35000,
  sampling_interval_miles: 25 as const,
}

describe('toApiError', () => {
  it('maps validation errors with field messages', async () => {
    const error = await toApiError(
      jsonResponse(400, {
        error: { code: 'validation_error', message: 'Invalid request.', fields: { load_weight_lb: ['Too heavy.'] } },
      }),
    )
    expect(error).toMatchObject({ kind: 'validation', retryable: false, status: 400 })
    expect(error.fieldErrors).toEqual({ load_weight_lb: 'Too heavy.' })
  })

  it('maps an unknown location to its form field', async () => {
    const error = await toApiError(
      jsonResponse(422, { error: { code: 'location_not_found', message: 'No match for "Atlantis".', field: 'origin' } }),
    )
    expect(error.kind).toBe('not_found')
    expect(error.fieldErrors).toEqual({ origin: 'No match for "Atlantis".' })
  })

  it.each([
    [503, 'provider_unavailable', 'provider'],
    [504, 'provider_timeout', 'provider'],
    [429, 'rate_limited', 'rate_limited'],
    [500, 'internal_error', 'server'],
  ])('treats %s %s as a retryable %s error', async (status, code, kind) => {
    const error = await toApiError(jsonResponse(status, { error: { code, message: 'Try again.' } }))
    expect(error).toMatchObject({ kind, retryable: true })
  })

  it('handles a non-JSON error body without leaking it', async () => {
    const error = await toApiError(new Response('<html>Bad gateway</html>', { status: 502 }))
    expect(error.code).toBe('http_502')
    expect(error.message).not.toContain('<html>')
    expect(error.kind).toBe('provider')
  })
})

describe('analyzeRoutes', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('posts the request as JSON and returns the parsed body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { routes: [] }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(analyzeRoutes(body)).resolves.toEqual({ routes: [] })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/routes/analyze/')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual(body)
  })

  it('reports network failures as retryable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = await analyzeRoutes(body).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ kind: 'network', retryable: true })
  })

  it('propagates caller cancellation untouched', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init: RequestInit) => {
        return new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        })
      }),
    )
    const controller = new AbortController()
    const pending = analyzeRoutes(body, controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })
})
