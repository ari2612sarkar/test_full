import type { RouteAnalysis } from '../../types/api'
import { RISK_STYLES } from '../../utils/risk'

/** Risk along the route, each segment's width proportional to the miles it covers. */
export function RouteRiskStrip({ route }: { route: RouteAnalysis }) {
  const total = route.checkpoints.reduce((sum, cp) => sum + cp.covered_miles, 0) || 1
  return (
    <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100" role="img" aria-label={`Risk profile of ${route.label} from origin to destination`}>
      {route.checkpoints.map((cp) => (
        <span
          key={cp.id}
          className="h-full"
          style={{ width: `${(cp.covered_miles / total) * 100}%`, backgroundColor: RISK_STYLES[cp.risk.level].color }}
          title={`Mile ${cp.distance_miles.toFixed(0)}: ${RISK_STYLES[cp.risk.level].label}`}
        />
      ))}
    </div>
  )
}
