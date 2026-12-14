import { useCallback, useMemo, useState } from 'react'
import { MapContainer, TileLayer } from 'react-leaflet'

import type { AnalysisResponse, Checkpoint, RouteAnalysis } from '../../types/api'
import type { HeatmapMetric } from '../../utils/colorScales'
import { truckPositionAt } from '../../utils/truckPosition'
import { Spinner } from '../ui/Spinner'
import { CheckpointDetail } from '../weather/CheckpointDetail'
import { ForecastControls } from '../weather/ForecastControls'
import { CheckpointMarkers } from './CheckpointMarkers'
import { CorridorHeatmap } from './CorridorHeatmap'
import { EndpointMarkers } from './EndpointMarkers'
import { MapLegend } from './MapLegend'
import { FitToRoutes, FollowCheckpoint, InvalidateSizeOnResize, ProviderAttribution } from './MapViewport'
import { RouteLines } from './RouteLines'
import { TruckMarker } from './TruckMarker'

const US_CENTER: [number, number] = [39.5, -96]
// Keyless OpenStreetMap tiles by default. A deployment can point these at a keyed tile
// provider (one that allows browser-side keys) without a code change.
const TILE_URL = import.meta.env.VITE_MAP_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const TILE_ATTRIBUTION =
  import.meta.env.VITE_MAP_TILE_ATTRIBUTION ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

interface MapPanelProps {
  data: AnalysisResponse | null
  loading: boolean
  selectedRoute: RouteAnalysis | null
  selectedCheckpoint: Checkpoint | null
  onSelectRoute: (routeId: string) => void
  onSelectCheckpoint: (checkpointId: string, routeId: string) => void
  onClearCheckpoint: () => void
}

export function MapPanel({
  data,
  loading,
  selectedRoute,
  selectedCheckpoint,
  onSelectRoute,
  onSelectCheckpoint,
  onClearCheckpoint,
}: MapPanelProps) {
  const [hour, setHour] = useState(0)
  const [metric, setMetric] = useState<HeatmapMetric>('risk')
  const [heatmapEnabled, setHeatmapEnabled] = useState(true)
  const [playing, setPlaying] = useState(false)

  // Start every new analysis at departure (hour 0), without an extra effect pass.
  const analysisId = data?.analysis.id ?? null
  const [shownAnalysisId, setShownAnalysisId] = useState(analysisId)
  if (shownAnalysisId !== analysisId) {
    setShownAnalysisId(analysisId)
    setHour(0)
    setPlaying(false)
  }

  const timeZone = data?.analysis.departure.timezone ?? 'UTC'
  const truck = useMemo(() => {
    if (!data || !selectedRoute) return null
    const moment = new Date(data.heatmap.times[hour])
    return { routeLabel: selectedRoute.label, position: truckPositionAt(selectedRoute.checkpoints, moment) }
  }, [data, selectedRoute, hour])

  const attribution = data
    ? `${data.analysis.providers.weather.attribution} · ${data.analysis.providers.routing.attribution.split(',')[0]}`
    : null

  const navigateCheckpoint = useCallback(
    (checkpointId: string) => selectedRoute && onSelectCheckpoint(checkpointId, selectedRoute.id),
    [onSelectCheckpoint, selectedRoute],
  )

  return (
    <div className="absolute inset-0">
      <MapContainer center={US_CENTER} zoom={4} minZoom={3} className="h-full w-full" worldCopyJump>
        <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} maxZoom={19} className="basemap-tiles" />
        <InvalidateSizeOnResize />
        {attribution && <ProviderAttribution text={attribution} />}
        {data && (
          <>
            <FitToRoutes analysisId={data.analysis.id} routes={data.routes} />
            <CorridorHeatmap
              heatmap={data.heatmap}
              metric={metric}
              hour={hour}
              enabled={heatmapEnabled}
              samplingIntervalMiles={data.analysis.sampling_interval_miles}
            />
            <RouteLines
              routes={data.routes}
              selectedRouteId={selectedRoute?.id ?? null}
              recommendedRouteId={data.recommended_route_id}
              onSelectRoute={onSelectRoute}
            />
            <CheckpointMarkers
              routes={data.routes}
              selectedRouteId={selectedRoute?.id ?? null}
              selectedCheckpointId={selectedCheckpoint?.id ?? null}
              timeZone={timeZone}
              onSelectCheckpoint={onSelectCheckpoint}
            />
            <EndpointMarkers origin={data.analysis.origin} destination={data.analysis.destination} />
            {truck && <TruckMarker position={truck.position} label={`${truck.routeLabel} at +${hour} h`} />}
            <FollowCheckpoint checkpoint={selectedCheckpoint} />
          </>
        )}
      </MapContainer>

      {!data && !loading && (
        <div className="pointer-events-none absolute inset-x-0 top-4 z-[500] flex justify-center px-4">
          <p className="rounded-full border border-slate-200 bg-white/95 px-4 py-2 text-xs text-slate-600 shadow-sm">
            Routes, checkpoints and the forecast heatmap appear here after you analyze a trip.
          </p>
        </div>
      )}

      {loading && (
        <div className="absolute inset-0 z-[600] flex items-center justify-center bg-white/45" aria-hidden>
          <div className="flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-md">
            <Spinner className="h-4 w-4 text-brand-600" /> Analyzing routes…
          </div>
        </div>
      )}

      {data && selectedRoute && selectedCheckpoint && (
        <div className="absolute top-3 right-3 left-3 z-[700] max-h-[calc(100%-1.5rem)] overflow-y-auto sm:left-auto sm:w-80">
          <CheckpointDetail
            route={selectedRoute}
            checkpoint={selectedCheckpoint}
            timeZone={timeZone}
            onClose={onClearCheckpoint}
            onNavigate={navigateCheckpoint}
          />
        </div>
      )}

      {data && (
        <>
          <div className="absolute bottom-7 left-3 z-[650] hidden md:block">
            <MapLegend metric={metric} heatmapEnabled={heatmapEnabled} />
          </div>
          <div className="absolute right-3 bottom-7 left-3 z-[650] md:left-[200px] xl:right-auto xl:left-1/2 xl:w-[620px] xl:-translate-x-1/2">
            <ForecastControls
              heatmap={data.heatmap}
              timeZone={timeZone}
              hour={hour}
              onHourChange={setHour}
              metric={metric}
              onMetricChange={setMetric}
              enabled={heatmapEnabled}
              onEnabledChange={setHeatmapEnabled}
              playing={playing}
              onPlayingChange={setPlaying}
              truck={truck}
            />
          </div>
        </>
      )}
    </div>
  )
}
