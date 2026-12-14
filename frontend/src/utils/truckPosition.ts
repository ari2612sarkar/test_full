import type { Checkpoint } from '../types/api'

export type TruckPosition =
  | { state: 'before_departure' }
  | { state: 'arrived' }
  | { state: 'en_route'; lat: number; lon: number; distanceMiles: number }

/**
 * Where the truck is at `moment` along one route, interpolated linearly between
 * the two checkpoints whose ETAs bracket it. Used only to place the slider's
 * truck marker; it does not affect any risk or ranking calculation.
 */
export function truckPositionAt(checkpoints: Checkpoint[], moment: Date): TruckPosition {
  if (checkpoints.length === 0) return { state: 'before_departure' }
  const time = moment.getTime()
  const times = checkpoints.map((cp) => new Date(cp.eta).getTime())
  if (time < times[0]) return { state: 'before_departure' }
  if (time >= times[times.length - 1]) return { state: 'arrived' }
  let i = 1
  while (i < times.length && times[i] <= time) i += 1
  const [a, b] = [checkpoints[i - 1], checkpoints[i]]
  const span = times[i] - times[i - 1]
  const t = span > 0 ? (time - times[i - 1]) / span : 0
  return {
    state: 'en_route',
    lat: a.lat + (b.lat - a.lat) * t,
    lon: a.lon + (b.lon - a.lon) * t,
    distanceMiles: a.distance_miles + (b.distance_miles - a.distance_miles) * t,
  }
}
