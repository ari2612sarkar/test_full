import clsx from 'clsx'

import type { AnalysisResponse, CriterionKey } from '../../types/api'
import { formatDuration } from '../../utils/format'

function formatValue(key: CriterionKey, value: number): string {
  if (key === 'average_risk') return value.toFixed(2)
  if (key === 'travel_time') return formatDuration(value * 60)
  return `${value.toFixed(1)} mi`
}

/** Criteria × routes matrix; highlights the criterion that separated each route from the winner. */
export function RankingTable({ data }: { data: AnalysisResponse }) {
  const { recommendation } = data
  if (recommendation.ranking.length < 2 || recommendation.status !== 'recommended') return null
  const labels = Object.fromEntries(data.routes.map((route) => [route.id, route.label.replace('Route ', '')]))

  return (
    <section className="panel p-4" aria-label="Ranking criteria">
      <h2 className="text-sm font-semibold text-slate-900">How the routes compare</h2>
      <p className="mt-0.5 text-xs text-slate-500">Criteria are applied in order; the first difference decides.</p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-slate-500">
              <th scope="col" className="py-1 pr-2 text-left font-medium">Criterion</th>
              {recommendation.ranking.map((entry) => (
                <th key={entry.route_id} scope="col" className="px-1.5 py-1 text-right font-semibold text-slate-800">
                  {labels[entry.route_id]}
                  {entry.route_id === recommendation.recommended_route_id ? ' ★' : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {recommendation.criteria.map((criterion, index) => (
              <tr key={criterion.key}>
                <th scope="row" className="py-1.5 pr-2 text-left font-normal text-slate-600">
                  <span className="mr-1 text-slate-400">{index + 1}.</span>
                  {criterion.label}
                </th>
                {recommendation.ranking.map((entry) => {
                  const decided = entry.deciding_criterion === criterion.key
                  return (
                    <td
                      key={entry.route_id}
                      className={clsx(
                        'px-1.5 py-1.5 text-right tabular-nums',
                        decided ? 'font-semibold text-red-700' : 'text-slate-800',
                      )}
                      title={decided ? entry.explanation : undefined}
                    >
                      {formatValue(criterion.key, entry.values[criterion.key])}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] text-slate-500">
        Red marks the criterion where a route fell behind the recommendation. No Travel miles rank first as a
        safety interpretation: No Travel is stricter than Severe.
      </p>
    </section>
  )
}
