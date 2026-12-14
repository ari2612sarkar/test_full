import { CircleAlert, ShieldCheck } from 'lucide-react'

import type { AnalysisResponse } from '../../types/api'
import { formatDuration, formatMiles } from '../../utils/format'
import { routeColor } from '../../utils/routeColors'
import { RiskBadge } from '../ui/RiskBadge'

export function RecommendationCard({ data }: { data: AnalysisResponse }) {
  const { recommendation } = data
  const route = data.routes.find((r) => r.id === data.recommended_route_id)

  if (recommendation.status !== 'recommended' || !route) {
    return (
      <section className="panel border-amber-200 bg-amber-50 p-4" aria-label="Recommendation">
        <div className="flex items-start gap-2.5">
          <CircleAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden />
          <div>
            <h2 className="text-sm font-semibold text-amber-900">No recommendation available</h2>
            <p className="mt-1 text-sm text-amber-800">
              Weather forecasts could not be obtained for any route, so risk can't be compared. Routes are shown
              with Unknown risk — not Low.
            </p>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="panel overflow-hidden" aria-label="Recommendation">
      <div className="bg-brand-900 px-4 py-3 text-white">
        <p className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-brand-200 uppercase">
          <ShieldCheck className="h-3.5 w-3.5" aria-hidden /> Recommended route
        </p>
        <div className="mt-1 flex items-center justify-between gap-2">
          <p className="flex items-center gap-2 text-lg font-semibold">
            <span className="h-3 w-3 rounded-full ring-2 ring-white/70" style={{ backgroundColor: routeColor(route.provider_rank) }} aria-hidden />
            {route.label}
          </p>
          <RiskBadge level={route.risk_summary.overall_level} size="md" />
        </div>
        <p className="mt-0.5 text-xs text-brand-100">
          {route.via ? `via ${route.via} · ` : ''}
          {formatMiles(route.distance_miles, 0)} · {formatDuration(route.duration_seconds)}
        </p>
      </div>
      <div className="px-4 py-3">
        <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Why this route</h3>
        <ul className="mt-1.5 space-y-1.5 text-sm text-slate-700">
          {recommendation.reasons.map((reason) => (
            <li key={reason} className="flex gap-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" aria-hidden />
              <span>{reason}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
