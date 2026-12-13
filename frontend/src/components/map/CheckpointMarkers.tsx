import L from 'leaflet'
import { memo, useMemo } from 'react'
import { CircleMarker, Pane, Tooltip } from 'react-leaflet'

import type { RouteAnalysis } from '../../types/api'
import { formatTime } from '../../utils/format'
import { RISK_STYLES } from '../../utils/risk'

interface CheckpointMarkersProps {
  routes: RouteAnalysis[]
  selectedRouteId: string | null
  selectedCheckpointId: string | null
  timeZone: string
  onSelectCheckpoint: (checkpointId: string, routeId: string) => void
}

/** Risk-coloured checkpoint dots for every route; the selected route's are emphasised. */
export const CheckpointMarkers = memo(function CheckpointMarkers({
  routes,
  selectedRouteId,
  selectedCheckpointId,
  timeZone,
  onSelectCheckpoint,
}: CheckpointMarkersProps) {
  const renderer = useMemo(() => L.canvas({ pane: 'checkpoints', tolerance: 4 }), [])
  // Selected route last so its markers paint above other routes' markers.
  const ordered = [...routes].sort((a, b) => Number(a.id === selectedRouteId) - Number(b.id === selectedRouteId))
  return (
    <Pane name="checkpoints" style={{ zIndex: 450 }}>
      {ordered.flatMap((route) => {
        const routeSelected = route.id === selectedRouteId
        return route.checkpoints.map((checkpoint) => {
          const style = RISK_STYLES[checkpoint.risk.level]
          const selected = checkpoint.id === selectedCheckpointId
          return (
            <CircleMarker
              key={`${checkpoint.id}-${selected ? 's' : routeSelected ? 'r' : 'i'}`}
              center={[checkpoint.lat, checkpoint.lon]}
              radius={selected ? 9 : routeSelected ? 6 : 3.5}
              pathOptions={{
                renderer,
                color: selected ? '#0f172a' : '#ffffff',
                weight: selected ? 3 : routeSelected ? 2 : 1,
                fillColor: style.color,
                fillOpacity: routeSelected ? 1 : 0.65,
                opacity: routeSelected ? 1 : 0.7,
              }}
              eventHandlers={{ click: () => onSelectCheckpoint(checkpoint.id, route.id) }}
              bubblingMouseEvents={false}
            >
              <Tooltip direction="top" offset={[0, -6]} className="checkpoint-tooltip">
                <span className="font-semibold">
                  {route.label} · mile {checkpoint.distance_miles.toFixed(0)}
                </span>
                <br />
                ETA {formatTime(checkpoint.eta, timeZone)} · {style.label}
              </Tooltip>
            </CircleMarker>
          )
        })
      })}
    </Pane>
  )
})
