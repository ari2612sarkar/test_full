import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError, analyzeRoutes } from '../services/apiClient'
import type { AnalysisRequestBody, AnalysisResponse } from '../types/api'

export type AnalysisState =
  | { status: 'idle' }
  | { status: 'loading'; request: AnalysisRequestBody; startedAt: number; previous: AnalysisResponse | null }
  | { status: 'success'; request: AnalysisRequestBody; data: AnalysisResponse }
  | { status: 'error'; request: AnalysisRequestBody; error: ApiError; previous: AnalysisResponse | null }

/**
 * Runs one analysis at a time. A new submission aborts the previous request so a
 * slow earlier response can never overwrite a newer one.
 */
export function useRouteAnalysis() {
  const [state, setState] = useState<AnalysisState>({ status: 'idle' })
  const controllerRef = useRef<AbortController | null>(null)

  useEffect(() => () => controllerRef.current?.abort(), [])

  const run = useCallback((request: AnalysisRequestBody) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller

    setState((current) => ({
      status: 'loading',
      request,
      startedAt: Date.now(),
      previous: current.status === 'success' ? current.data : current.status === 'idle' ? null : current.previous,
    }))

    analyzeRoutes(request, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ status: 'success', request, data })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const apiError =
          error instanceof ApiError
            ? error
            : new ApiError({ kind: 'server', code: 'unexpected', message: 'Something went wrong.', status: null })
        setState((current) => ({
          status: 'error',
          request,
          error: apiError,
          previous: current.status === 'loading' ? current.previous : null,
        }))
      })
  }, [])

  const retry = useCallback(() => {
    if (state.status === 'error') run(state.request)
  }, [state, run])

  return { state, run, retry }
}
