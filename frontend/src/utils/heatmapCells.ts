import type { CorridorHeatmap } from '../types/api'
import { type HeatmapMetric, hexToRgb, scaleColor } from './colorScales'
import { RISK_STYLES, levelFromScore } from './risk'

export interface HeatCell {
  rgb: [number, number, number]
  alpha: number
  /** Draw order; higher values paint on top so hazards are never hidden. */
  order: number
}

const SERIES: Record<Exclude<HeatmapMetric, 'risk'>, keyof CorridorHeatmap> = {
  wind: 'wind_speed_mph',
  rain: 'rain_in_per_hr',
  snow: 'snow_in_per_hr',
}

/**
 * Colour cells for one slider hour. Risk scores were computed by the backend
 * risk engine; this only maps them (or raw measurements) to colours.
 */
export function heatCellsForHour(heatmap: CorridorHeatmap, metric: HeatmapMetric, hour: number): Array<HeatCell | null> {
  if (metric === 'risk') {
    return heatmap.risk.map((row) => {
      const score = row[hour]
      if (score === null || score === undefined) return null
      return { rgb: hexToRgb(RISK_STYLES[levelFromScore(score)].color), alpha: 1, order: score }
    })
  }
  const series = heatmap[SERIES[metric]] as Array<Array<number | null>>
  return series.map((row) => {
    const value = row[hour]
    if (value === null || value === undefined) return null
    const { rgb, alpha } = scaleColor(metric, value)
    return { rgb, alpha, order: value }
  })
}
