import type { AnalysisRequestBody, AnalysisResponse, ApiErrorBody, HealthResponse } from '../types/api'

/** Empty in development (Vite proxies /api); the API origin in production builds. */
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

const ANALYSIS_TIMEOUT_MS = 90_000
const HEALTH_TIMEOUT_MS = 8_000

export type ApiErrorKind = 'validation' | 'not_found' | 'provider' | 'rate_limited' | 'network' | 'timeout' | 'server'

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly code: string
  readonly status: number | null
  /** Field-level messages keyed by request field name. */
  readonly fieldErrors: Record<string, string>
  readonly retryable: boolean

  constructor(options: {
    kind: ApiErrorKind
    code: string
    message: string
    status: number | null
    fieldErrors?: Record<string, string>
  }) {
    super(options.message)
    this.name = 'ApiError'
    this.kind = options.kind
    this.code = options.code
    this.status = options.status
    this.fieldErrors = options.fieldErrors ?? {}
    this.retryable = ['provider', 'rate_limited', 'network', 'timeout', 'server'].includes(options.kind)
  }
}

function kindFor(status: number, code: string): ApiErrorKind {
  if (status === 429) return 'rate_limited'
  if (code === 'validation_error' || status === 400 || status === 413) return 'validation'
  if (code === 'location_not_found' || code === 'no_route_found' || code === 'route_too_long') return 'not_found'
  if (code.startsWith('provider_') || status === 502 || status === 503 || status === 504) return 'provider'
  return 'server'
}

function flattenFieldErrors(body: ApiErrorBody['error']): Record<string, string> {
  const result: Record<string, string> = {}
  for (const [field, messages] of Object.entries(body.fields ?? {})) {
    const first = Array.isArray(messages) ? messages[0] : messages
    if (first) result[field] = String(first)
  }
  if (body.field && !result[body.field]) result[body.field] = body.message
  return result
}

export async function toApiError(response: Response): Promise<ApiError> {
  let body: ApiErrorBody | null = null
  try {
    body = (await response.json()) as ApiErrorBody
  } catch {
    body = null
  }
  const code = body?.error?.code ?? `http_${response.status}`
  const message = body?.error?.message ?? `The server returned an unexpected error (${response.status}).`
  return new ApiError({
    kind: kindFor(response.status, code),
    code,
    message,
    status: response.status,
    fieldErrors: body?.error ? flattenFieldErrors(body.error) : {},
  })
}

async function request<T>(path: string, init: RequestInit, timeoutMs: number, signal?: AbortSignal): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(new DOMException('Timed out', 'TimeoutError')), timeoutMs)
  const onAbort = () => controller.abort(signal?.reason)
  signal?.addEventListener('abort', onAbort)
  try {
    let response: Response
    try {
      response = await fetch(`${API_BASE_URL}${path}`, {
        ...init,
        headers: { Accept: 'application/json', ...init.headers },
        signal: controller.signal,
      })
    } catch (error) {
      if (signal?.aborted) throw error
      if (controller.signal.reason instanceof DOMException && controller.signal.reason.name === 'TimeoutError') {
        throw new ApiError({
          kind: 'timeout',
          code: 'client_timeout',
          message: 'The analysis took too long to respond. Please try again.',
          status: null,
        })
      }
      throw new ApiError({
        kind: 'network',
        code: 'network_error',
        message: 'Could not reach the routing service. Check your connection and try again.',
        status: null,
      })
    }
    if (!response.ok) throw await toApiError(response)
    return (await response.json()) as T
  } finally {
    window.clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }
}

export function analyzeRoutes(body: AnalysisRequestBody, signal?: AbortSignal): Promise<AnalysisResponse> {
  return request<AnalysisResponse>(
    '/api/v1/routes/analyze/',
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    ANALYSIS_TIMEOUT_MS,
    signal,
  )
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>('/api/v1/health/', { method: 'GET' }, HEALTH_TIMEOUT_MS, signal)
}
