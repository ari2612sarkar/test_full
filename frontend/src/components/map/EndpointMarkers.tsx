import L from 'leaflet'
import { memo } from 'react'
import { Marker, Tooltip } from 'react-leaflet'

import type { Place } from '../../types/api'

const originIcon = L.divIcon({
  className: 'endpoint-marker',
  html: '<div style="width:18px;height:18px;border-radius:9999px;background:#082d39;border:4px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4)"></div>',
  iconSize: [18, 18],
  iconAnchor: [9, 9],
})

const destinationIcon = L.divIcon({
  className: 'endpoint-marker',
  html: `<svg width="28" height="36" viewBox="0 0 28 36" aria-hidden="true">
    <path d="M14 35s11-11.3 11-20A11 11 0 0 0 3 15c0 8.7 11 20 11 20z" fill="#082d39" stroke="#fff" stroke-width="2.5"/>
    <circle cx="14" cy="15" r="4.2" fill="#fff"/></svg>`,
  iconSize: [28, 36],
  iconAnchor: [14, 34],
})

interface EndpointMarkersProps {
  origin: Place
  destination: Place
}

export const EndpointMarkers = memo(function EndpointMarkers({ origin, destination }: EndpointMarkersProps) {
  return (
    <>
      <Marker position={[origin.lat, origin.lon]} icon={originIcon} keyboard={false} zIndexOffset={1000}>
        <Tooltip direction="right" offset={[10, 0]} className="checkpoint-tooltip">
          <span className="font-semibold">Origin</span> · {origin.label}
        </Tooltip>
      </Marker>
      <Marker position={[destination.lat, destination.lon]} icon={destinationIcon} keyboard={false} zIndexOffset={1000}>
        <Tooltip direction="right" offset={[12, -18]} className="checkpoint-tooltip">
          <span className="font-semibold">Destination</span> · {destination.label}
        </Tooltip>
      </Marker>
    </>
  )
})
