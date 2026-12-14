import { useCallback, useMemo, useState } from 'react'

import { AnalysisError, AnalysisProgress, EmptyState } from '../components/dashboard/AnalysisStatus'
import { RankingTable } from '../components/dashboard/RankingTable'
import { RecommendationCard } from '../components/dashboard/RecommendationCard'
import { WarningsList } from '../components/dashboard/WarningsList'
import { TripForm } from '../components/forms/TripForm'
import { AppHeader } from '../components/layout/AppHeader'
import { MapPanel } from '../components/map/MapPanel'
import { RouteCard } from '../components/routes/RouteCard'
import { CheckpointTable } from '../components/weather/CheckpointTable'
import { useRouteAnalysis } from '../hooks/useRouteAnalysis'
import type { AnalysisRequestBody } from '../types/api'
import { formatDateTime, formatPounds } from '../utils/format'

export function App() {
  const { state, run, retry } = useRouteAnalysis()
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null)
  const [selectedCheckpointId, setSelectedCheckpointId] = useState<string | null>(null)
  const [formCollapsed, setFormCollapsed] = useState(false)

  // Keep showing the previous result while a new analysis loads or if it fails.
  const data =
    state.status === 'success' ? state.data : state.status === 'loading' || state.status === 'error' ? state.previous : null
  const loading = state.status === 'loading'

  // When a new analysis arrives, select its recommended route and collapse the form.
  const [shownAnalysisId, setShownAnalysisId] = useState<string | null>(null)
  if (state.status === 'success' && state.data.analysis.id !== shownAnalysisId) {
    setShownAnalysisId(state.data.analysis.id)
    setSelectedRouteId(state.data.recommended_route_id ?? state.data.routes[0]?.id ?? null)
    setSelectedCheckpointId(null)
    setFormCollapsed(true)
  }

  const submit = useCallback(
    (body: AnalysisRequestBody) => {
      run(body)
    },
    [run],
  )

  const selectRoute = useCallback((routeId: string) => {
    setSelectedRouteId(routeId)
    setSelectedCheckpointId(null)
  }, [])

  const selectCheckpoint = useCallback((checkpointId: string, routeId: string) => {
    setSelectedRouteId(routeId)
    setSelectedCheckpointId(checkpointId)
  }, [])

  const selectedRoute = useMemo(
    () => data?.routes.find((route) => route.id === selectedRouteId) ?? null,
    [data, selectedRouteId],
  )
  const selectedCheckpoint = useMemo(
    () => selectedRoute?.checkpoints.find((cp) => cp.id === selectedCheckpointId) ?? null,
    [selectedRoute, selectedCheckpointId],
  )

  const ranking = useMemo(
    () => new Map((data?.recommendation.ranking ?? []).map((entry) => [entry.route_id, entry])),
    [data],
  )
  const orderedRoutes = useMemo(
    () => [...(data?.routes ?? [])].sort((a, b) => (ranking.get(a.id)?.rank ?? 99) - (ranking.get(b.id)?.rank ?? 99)),
    [data, ranking],
  )

  const serverFieldErrors = state.status === 'error' ? state.error.fieldErrors : {}
  const timeZone = data?.analysis.departure.timezone ?? 'UTC'

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh lg:overflow-hidden">
      <AppHeader />
      <main className="flex flex-1 flex-col lg:min-h-0 lg:flex-row">
        <aside className="w-full shrink-0 space-y-3 border-slate-200 bg-slate-50 p-3 lg:w-[400px] lg:overflow-y-auto lg:border-r xl:w-[430px]">
          <TripForm
            onSubmit={submit}
            isSubmitting={loading}
            serverFieldErrors={serverFieldErrors}
            collapsed={formCollapsed && !loading && state.status === 'success'}
            onExpand={() => setFormCollapsed(false)}
          />

          {state.status === 'loading' && <AnalysisProgress startedAt={state.startedAt} />}
          {state.status === 'error' && <AnalysisError error={state.error} onRetry={retry} />}
          {state.status === 'idle' && <EmptyState />}

          {data && (
            <div className="space-y-3" aria-live="polite">
              {state.status === 'success' && (
                <p className="text-xs text-slate-500">
                  {data.analysis.origin.label} → {data.analysis.destination.label} · departs{' '}
                  {formatDateTime(data.analysis.departure.local, timeZone)} · {formatPounds(data.analysis.load_weight_lb)}{' '}
                  · {data.analysis.returned_route_count} of {data.analysis.requested_route_count} routes returned
                </p>
              )}
              <RecommendationCard data={data} />
              {/* The recommendation card already explains a missing recommendation. */}
              <WarningsList warnings={data.warnings.filter((w) => w.code !== 'recommendation_unavailable')} />
              <h2 className="pt-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">Route alternatives</h2>
              {orderedRoutes.map((route) => (
                <RouteCard
                  key={route.id}
                  route={route}
                  rank={data.recommendation.status === 'recommended' ? (ranking.get(route.id)?.rank ?? null) : null}
                  recommended={route.id === data.recommended_route_id}
                  selected={route.id === selectedRouteId}
                  explanation={ranking.get(route.id)?.explanation ?? null}
                  timeZone={timeZone}
                  onSelect={selectRoute}
                />
              ))}
              <RankingTable data={data} />
            </div>
          )}

          <footer className="px-1 pt-2 pb-4 text-[11px] leading-relaxed text-slate-500">
            Forecasts can change; always follow official road and weather advisories. Data: Open-Meteo (weather),
            Valhalla/OSRM, Nominatim and map tiles (OpenStreetMap contributors).
          </footer>
        </aside>

        <section className="flex flex-1 flex-col lg:min-h-0" aria-label="Route map">
          {/* Explicit height on small screens; fills the remaining column on desktop. */}
          <div className="relative h-[62vh] min-h-[380px] lg:h-auto lg:min-h-0 lg:flex-1">
            <MapPanel
              data={data}
              loading={loading}
              selectedRoute={selectedRoute}
              selectedCheckpoint={selectedCheckpoint}
              onSelectRoute={selectRoute}
              onSelectCheckpoint={selectCheckpoint}
              onClearCheckpoint={() => setSelectedCheckpointId(null)}
            />
          </div>
          {data && selectedRoute && (
            <CheckpointTable
              route={selectedRoute}
              selectedCheckpointId={selectedCheckpointId}
              timeZone={timeZone}
              onSelectCheckpoint={(checkpointId) => selectCheckpoint(checkpointId, selectedRoute.id)}
            />
          )}
        </section>
      </main>
    </div>
  )
}
