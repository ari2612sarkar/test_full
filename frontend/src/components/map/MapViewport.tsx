import L from 'leaflet'
import { useEffect } from 'react'
import { useMap } from 'react-leaflet'

import type { Checkpoint, RouteAnalysis } from '../../types/api'

/** Fits the map to all routes whenever a new analysis arrives. */
export function FitToRoutes({ analysisId, routes }: { analysisId: string; routes: RouteAnalysis[] }) {
  const map = useMap()
  useEffect(() => {
    const points = routes.flatMap((route) => route.geometry)
    if (points.length === 0) return
    // The forecast controls overlay the bottom of the map, so reserve room for them.
    const height = map.getSize().y
    const bottom = Math.round(Math.min(210, height * 0.38))
    map.fitBounds(L.latLngBounds(points), {
      paddingTopLeft: [40, 56],
      paddingBottomRight: [40, bottom],
      maxZoom: 11,
    })
    // Refit only for a new analysis (keyed by id), not on route selection.
  }, [analysisId, map]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

/** Keeps the selected checkpoint in view without changing the zoom level. */
export function FollowCheckpoint({ checkpoint }: { checkpoint: Checkpoint | null }) {
  const map = useMap()
  useEffect(() => {
    if (!checkpoint) return
    const target = L.latLng(checkpoint.lat, checkpoint.lon)
    if (!map.getBounds().pad(-0.1).contains(target)) map.panTo(target, { animate: true })
  }, [checkpoint, map])
  return null
}

/** Leaflet measures its container once; re-measure when the layout around it changes. */
export function InvalidateSizeOnResize() {
  const map = useMap()
  useEffect(() => {
    const container = map.getContainer()
    const observer = new ResizeObserver(() => map.invalidateSize({ animate: false }))
    observer.observe(container)
    return () => observer.disconnect()
  }, [map])
  return null
}

/** Adds data-provider credits (required by Open-Meteo's CC BY 4.0 licence). */
export function ProviderAttribution({ text }: { text: string }) {
  const map = useMap()
  useEffect(() => {
    map.attributionControl.addAttribution(text)
    return () => {
      map.attributionControl.removeAttribution(text)
    }
  }, [map, text])
  return null
}
