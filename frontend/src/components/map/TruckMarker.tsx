import L from 'leaflet'
import { Marker, Tooltip } from 'react-leaflet'

import type { TruckPosition } from '../../utils/truckPosition'

const truckIcon = L.divIcon({
  className: 'endpoint-marker',
  html: `<div style="display:flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:9999px;background:#0d3d4c;border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35)">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/>
    <path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/>
    <circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg></div>`,
  iconSize: [30, 30],
  iconAnchor: [15, 15],
})

export function TruckMarker({ position, label }: { position: TruckPosition; label: string }) {
  if (position.state !== 'en_route') return null
  return (
    <Marker position={[position.lat, position.lon]} icon={truckIcon} keyboard={false} zIndexOffset={2000}>
      <Tooltip direction="top" offset={[0, -14]} className="checkpoint-tooltip">
        {label} · mile {position.distanceMiles.toFixed(0)}
      </Tooltip>
    </Marker>
  )
}
