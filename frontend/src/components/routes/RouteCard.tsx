import clsx from 'clsx'
import { Star } from 'lucide-react'
import { memo } from 'react'

import type { RiskLevel, RouteAnalysis } from '../../types/api'
import { formatDateTime, formatDuration, formatMiles } from '../../utils/format'
import { RISK_STYLES } from '../../utils/risk'
import { routeColor } from '../../utils/routeColors'
import { RiskBadge } from '../ui/RiskBadge'
import { RouteRiskStrip } from './RouteRiskStrip'

const MILE_LEVELS: RiskLevel[] = ['NO_TRAVEL', 'SEVERE', 'HIGH', 'MODERATE', 'LOW', 'UNKNOWN']

interface RouteCardProps {
  route: RouteAnalysis
  rank: number | null
  recommended: boolean
  selected: boolean
  explanation: string | null
  timeZone: string
  onSelect: (routeId: string) => void
}

export const RouteCard = memo(function RouteCard({
  route,
  rank,
  recommended,
  selected,
  explanation,
  timeZone,
  onSelect,
}: RouteCardProps) {
  const summary = route.risk_summary
  const coverage = Math.round(summary.weather_coverage_ratio * 100)
  return (
    <div
      role="button"
      tabIndex={0}
      aria-pressed={selected}
      aria-label={[
        route.label,
        recommended ? 'recommended' : null,
        formatMiles(route.distance_miles),
        formatDuration(route.duration_seconds),
        `overall risk ${RISK_STYLES[summary.overall_level].label}`,
      ]
        .filter(Boolean)
        .join(', ')}
      onClick={() => onSelect(route.id)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault()
          onSelect(route.id)
        }
      }}
      className={clsx(
        'panel cursor-pointer p-3.5 transition-shadow outline-none hover:shadow-md focus-visible:ring-2 focus-visible:ring-brand-500',
        selected && 'ring-2 ring-brand-600',
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2.5">
          <span
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-xs font-bold text-white"
            style={{ backgroundColor: routeColor(route.provider_rank) }}
            aria-hidden
          >
            {route.label.replace('Route ', '')}
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-900">
              {route.label}
              {rank !== null && <span className="ml-1.5 text-xs font-normal text-slate-500">rank {rank}</span>}
            </p>
            {route.via && <p className="truncate text-xs text-slate-500">via {route.via}</p>}
          </div>
        </div>
        {recommended ? (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-brand-700 px-2 py-0.5 text-[11px] font-semibold text-white">
            <Star className="h-3 w-3 fill-current" aria-hidden /> Recommended
          </span>
        ) : (
          <RiskBadge level={summary.overall_level} />
        )}
      </div>

      <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-slate-500">Distance</dt>
          <dd className="font-semibold text-slate-900 tabular-nums">{formatMiles(route.distance_miles, 0)}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Drive time</dt>
          <dd className="font-semibold text-slate-900 tabular-nums">{formatDuration(route.duration_seconds)}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Arrive</dt>
          <dd className="font-semibold text-slate-900">{formatDateTime(route.arrival_time, timeZone).replace(/, \d{4}/, '')}</dd>
        </div>
      </dl>

      <div className="mt-3">
        <RouteRiskStrip route={route} />
        <ul className="mt-2 grid grid-cols-3 gap-x-2 gap-y-1 text-[11px] text-slate-600">
          {MILE_LEVELS.map((level) => (
            <li key={level} className="flex items-center gap-1.5 tabular-nums">
              <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: RISK_STYLES[level].color }} aria-hidden />
              <span className="truncate">
                {RISK_STYLES[level].label} <span className="font-semibold text-slate-800">{summary.miles_by_level[level].toFixed(1)}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="mt-2.5 flex items-center justify-between border-t border-slate-100 pt-2 text-[11px] text-slate-500">
        <span>
          Avg risk{' '}
          <span className="font-semibold text-slate-800 tabular-nums">
            {summary.average_risk_score === null ? '—' : `${summary.average_risk_score.toFixed(2)} / 4`}
          </span>
        </span>
        <span className={clsx(coverage < 100 && 'font-semibold text-amber-700')}>Forecast coverage {coverage}%</span>
      </div>
      {explanation && !recommended && <p className="mt-2 text-xs text-slate-600">{explanation}</p>}
    </div>
  )
})
