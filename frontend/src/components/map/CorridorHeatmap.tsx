import { useEffect, useMemo, useRef } from 'react'
import { useMap } from 'react-leaflet'

import { useDebouncedValue } from '../../hooks/useDebouncedValue'
import type { CorridorHeatmap as CorridorHeatmapData } from '../../types/api'
import type { HeatmapMetric } from '../../utils/colorScales'
import { heatCellsForHour } from '../../utils/heatmapCells'
import { CorridorHeatLayer } from './CorridorHeatLayer'

const METERS_PER_MILE = 1609.344
/** Redraw the canvas once slider dragging pauses; all 49 hours are already loaded, so no request is made. */
const SLIDER_DEBOUNCE_MS = 60

interface CorridorHeatmapProps {
  heatmap: CorridorHeatmapData
  metric: HeatmapMetric
  hour: number
  enabled: boolean
  samplingIntervalMiles: number
}

/** React bridge for the imperative canvas layer (one layer instance per map). */
export function CorridorHeatmap({ heatmap, metric, hour, enabled, samplingIntervalMiles }: CorridorHeatmapProps) {
  const map = useMap()
  const layerRef = useRef<CorridorHeatLayer | null>(null)

  useEffect(() => {
    const layer = new CorridorHeatLayer()
    layer.addTo(map)
    layerRef.current = layer
    return () => {
      layer.remove()
      layerRef.current = null
    }
  }, [map])

  // Blobs slightly wider than the checkpoint spacing merge into a continuous corridor.
  const radiusMeters = samplingIntervalMiles * METERS_PER_MILE * 0.9
  useEffect(() => {
    layerRef.current?.setPoints(heatmap.points, radiusMeters)
  }, [heatmap, radiusMeters])

  const settledHour = useDebouncedValue(hour, SLIDER_DEBOUNCE_MS)
  const cells = useMemo(() => heatCellsForHour(heatmap, metric, settledHour), [heatmap, metric, settledHour])
  useEffect(() => {
    layerRef.current?.setCells(enabled ? cells : null)
  }, [cells, enabled])

  return null
}
