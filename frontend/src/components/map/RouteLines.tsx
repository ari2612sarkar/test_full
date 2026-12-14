import L from 'leaflet'
import { memo, useMemo } from 'react'
import { Pane, Polyline, Tooltip } from 'react-leaflet'

import type { RouteAnalysis } from '../../types/api'
import { routeColor } from '../../utils/routeColors'

interface RouteLinesProps {
  routes: RouteAnalysis[]
  selectedRouteId: string | null
  recommendedRouteId: string | null
  onSelectRoute: (routeId: string) => void
}

function RouteLabel({ route, recommended }: { route: RouteAnalysis; recommended: boolean }) {
  // Stagger label positions so labels of overlapping routes don't stack.
  const point = route.geometry[Math.floor(route.geometry.length * (0.35 + 0.12 * route.provider_rank))]
  if (!point) return null
  return (
    <Tooltip permanent direction="center" className="route-label" position={point} interactive={false}>
      <span
        style={{ backgroundColor: routeColor(route.provider_rank) }}
        className="-mx-2 -my-0.5 block rounded-md px-2 py-0.5"
      >
        {route.label.replace('Route ', '')}
        {recommended ? ' ★' : ''}
      </span>
    </Tooltip>
  )
}

/**
 * Route alternatives in distinct identity colours. Each canvas renderer is
 * bound to its own pane so the selected route (with a white casing) always
 * draws above the others, and checkpoints draw above both.
 */
export const RouteLines = memo(function RouteLines({
  routes,
  selectedRouteId,
  recommendedRouteId,
  onSelectRoute,
}: RouteLinesProps) {
  const idleRenderer = useMemo(() => L.canvas({ pane: 'routes-idle', tolerance: 8 }), [])
  const selectedRenderer = useMemo(() => L.canvas({ pane: 'routes-selected', tolerance: 8 }), [])
  const selected = routes.find((route) => route.id === selectedRouteId) ?? null

  return (
    <>
      <Pane name="routes-idle" style={{ zIndex: 410 }}>
        {routes
          .filter((route) => route.id !== selectedRouteId)
          .map((route) => (
            <Polyline
              key={route.id}
              positions={route.geometry}
              pathOptions={{ renderer: idleRenderer, color: routeColor(route.provider_rank), weight: 4, opacity: 0.55 }}
              eventHandlers={{ click: () => onSelectRoute(route.id) }}
            >
              <RouteLabel route={route} recommended={route.id === recommendedRouteId} />
            </Polyline>
          ))}
      </Pane>
      <Pane name="routes-selected" style={{ zIndex: 420 }}>
        {selected && (
          <>
            <Polyline
              key={`${selected.id}-casing`}
              positions={selected.geometry}
              pathOptions={{ renderer: selectedRenderer, color: '#ffffff', weight: 11, opacity: 0.95, interactive: false }}
            />
            <Polyline
              key={`${selected.id}-line`}
              positions={selected.geometry}
              pathOptions={{ renderer: selectedRenderer, color: routeColor(selected.provider_rank), weight: 6 }}
            >
              <RouteLabel route={selected} recommended={selected.id === recommendedRouteId} />
            </Polyline>
          </>
        )}
      </Pane>
    </>
  )
})
