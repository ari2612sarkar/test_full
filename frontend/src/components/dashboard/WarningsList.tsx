import clsx from 'clsx'
import { AlertTriangle, Info } from 'lucide-react'

import type { AnalysisWarning } from '../../types/api'

const CRITICAL = new Set(['weather_unavailable', 'recommendation_unavailable', 'no_travel_on_all_routes'])
const INFORMATIONAL = new Set(['fewer_routes_than_requested', 'heatmap_beyond_forecast_horizon'])

export function WarningsList({ warnings }: { warnings: AnalysisWarning[] }) {
  if (warnings.length === 0) return null
  return (
    <ul className="space-y-2" aria-label="Analysis notices">
      {warnings.map((warning) => {
        const critical = CRITICAL.has(warning.code)
        const info = INFORMATIONAL.has(warning.code)
        const Icon = info ? Info : AlertTriangle
        return (
          <li
            key={`${warning.code}-${warning.route_id ?? 'all'}`}
            className={clsx(
              'flex gap-2 rounded-md border px-3 py-2 text-xs',
              critical && 'border-red-200 bg-red-50 text-red-900',
              info && 'border-sky-200 bg-sky-50 text-sky-900',
              !critical && !info && 'border-amber-200 bg-amber-50 text-amber-900',
            )}
          >
            <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
            <span>{warning.message}</span>
          </li>
        )
      })}
    </ul>
  )
}
