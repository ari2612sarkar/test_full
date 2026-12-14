import { AlertOctagon, CloudOff, MapPinOff, RefreshCw, Route } from 'lucide-react'
import { useEffect, useState } from 'react'

import type { ApiError } from '../../services/apiClient'
import { Spinner } from '../ui/Spinner'

export function AnalysisProgress({ startedAt }: { startedAt: number }) {
  const [elapsed, setElapsed] = useState(() => Math.floor((Date.now() - startedAt) / 1000))
  useEffect(() => {
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - startedAt) / 1000)), 1000)
    return () => window.clearInterval(timer)
  }, [startedAt])

  return (
    <section className="panel p-4" aria-live="polite" aria-busy="true">
      <div className="flex items-center gap-2.5">
        <Spinner className="h-5 w-5 text-brand-600" />
        <p className="text-sm font-semibold text-slate-900">Analyzing routes… {elapsed}s</p>
      </div>
      <p className="mt-2 text-xs text-slate-600">
        Geocoding both locations, requesting truck route alternatives, sampling checkpoints along each route and
        fetching the forecast for each checkpoint's arrival time. This usually takes 5–30 seconds.
      </p>
      <div className="mt-3 h-1 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full w-1/3 animate-[progress_1.4s_ease-in-out_infinite] rounded-full bg-brand-500" />
      </div>
    </section>
  )
}

const ERROR_TITLES: Record<ApiError['kind'], string> = {
  validation: 'Please check the trip details',
  not_found: 'No route could be planned',
  provider: 'A data provider is unavailable',
  rate_limited: 'Too many requests',
  network: 'Connection problem',
  timeout: 'The analysis timed out',
  server: 'Something went wrong',
}

export function AnalysisError({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  const Icon = error.kind === 'not_found' ? MapPinOff : error.kind === 'provider' || error.kind === 'network' ? CloudOff : AlertOctagon
  return (
    <section className="panel border-red-200 p-4" role="alert">
      <div className="flex items-start gap-2.5">
        <Icon className="mt-0.5 h-5 w-5 shrink-0 text-red-600" aria-hidden />
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-900">{ERROR_TITLES[error.kind]}</h2>
          <p className="mt-1 text-sm text-slate-700">{error.message}</p>
          {error.retryable && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Retry analysis
            </button>
          )}
        </div>
      </div>
    </section>
  )
}

export function EmptyState() {
  return (
    <section className="panel p-4 text-sm text-slate-700">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
        <Route className="h-4 w-4 text-brand-600" aria-hidden /> How the analysis works
      </h2>
      <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-xs text-slate-600">
        <li>Up to three truck route alternatives are requested from the routing provider.</li>
        <li>Each route is sampled every 10, 25 or 50 road miles, and the truck's arrival time is estimated at each checkpoint.</li>
        <li>Wind, rain and snowfall are forecast for that arrival time and classified with the load-weight rules.</li>
        <li>Routes are ranked by No Travel, Severe and High miles, then average risk, then drive time.</li>
      </ol>
    </section>
  )
}
