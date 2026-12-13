import { describe, expect, it } from 'vitest'

import type { Checkpoint } from '../types/api'
import { truckPositionAt } from './truckPosition'

function checkpoint(index: number, eta: string, lat: number, distance: number): Checkpoint {
  return {
    id: `cp-${index}`,
    index,
    kind: 'checkpoint',
    lat,
    lon: -100,
    distance_miles: distance,
    covered_miles: 0,
    elapsed_seconds: 0,
    eta,
    weather: {} as Checkpoint['weather'],
    risk: {} as Checkpoint['risk'],
  }
}

const checkpoints = [
  checkpoint(0, '2026-12-14T15:00:00Z', 40, 0),
  checkpoint(1, '2026-12-14T16:00:00Z', 41, 50),
  checkpoint(2, '2026-12-14T18:00:00Z', 43, 150),
]

describe('truckPositionAt', () => {
  it('is before departure ahead of the first ETA', () => {
    expect(truckPositionAt(checkpoints, new Date('2026-12-14T14:59:00Z'))).toEqual({ state: 'before_departure' })
  })

  it('interpolates between the bracketing checkpoints', () => {
    const position = truckPositionAt(checkpoints, new Date('2026-12-14T17:00:00Z'))
    expect(position).toEqual({ state: 'en_route', lat: 42, lon: -100, distanceMiles: 100 })
  })

  it('starts at the origin at departure time', () => {
    expect(truckPositionAt(checkpoints, new Date('2026-12-14T15:00:00Z'))).toMatchObject({ distanceMiles: 0 })
  })

  it('reports arrival from the final ETA onwards', () => {
    expect(truckPositionAt(checkpoints, new Date('2026-12-14T18:00:00Z'))).toEqual({ state: 'arrived' })
  })

  it('handles a route without checkpoints', () => {
    expect(truckPositionAt([], new Date())).toEqual({ state: 'before_departure' })
  })
})
