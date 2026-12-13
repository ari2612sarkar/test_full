import { describe, expect, it } from 'vitest'

import type { CorridorHeatmap } from '../types/api'
import { heatCellsForHour } from './heatmapCells'
import { RISK_STYLES, levelFromScore } from './risk'

const heatmap = {
  risk: [
    [0, 4],
    [null, 2],
  ],
  wind_speed_mph: [
    [10, 70],
    [null, 0],
  ],
  rain_in_per_hr: [
    [0, 0.2],
    [null, 0],
  ],
  snow_in_per_hr: [
    [0, 1],
    [null, 0],
  ],
} as unknown as CorridorHeatmap

describe('levelFromScore', () => {
  it('maps backend scores to levels and never treats missing data as Low', () => {
    expect(levelFromScore(0)).toBe('LOW')
    expect(levelFromScore(4)).toBe('NO_TRAVEL')
    expect(levelFromScore(null)).toBe('UNKNOWN')
    expect(levelFromScore(undefined)).toBe('UNKNOWN')
    expect(levelFromScore(9)).toBe('UNKNOWN')
  })
})

describe('heatCellsForHour', () => {
  it('colours risk cells by the backend score and orders hazards on top', () => {
    const cells = heatCellsForHour(heatmap, 'risk', 1)
    expect(cells[0]).toEqual({ rgb: [0x7f, 0x1d, 0x1d], alpha: 1, order: 4 })
    expect(cells[1]?.order).toBe(2)
    expect(RISK_STYLES.NO_TRAVEL.color).toBe('#7f1d1d')
  })

  it('leaves missing forecast cells empty instead of colouring them', () => {
    expect(heatCellsForHour(heatmap, 'risk', 0)[1]).toBeNull()
    expect(heatCellsForHour(heatmap, 'wind', 0)[1]).toBeNull()
  })

  it('scales raw measurements, fading precipitation to transparent at zero', () => {
    const [calm] = heatCellsForHour(heatmap, 'rain', 0)
    const [wet] = heatCellsForHour(heatmap, 'rain', 1)
    expect(calm?.alpha).toBe(0)
    expect(wet?.alpha).toBeGreaterThan(0)
    expect(heatCellsForHour(heatmap, 'snow', 1)[0]?.order).toBe(1)
  })
})
