/**
 * Continuous colour scales for the weather heatmap's raw-measurement modes.
 * The domains are visual ranges only; they are not risk thresholds.
 */

export type HeatmapMetric = 'risk' | 'wind' | 'rain' | 'snow'

type Rgb = [number, number, number]

interface Scale {
  max: number
  unit: string
  stops: Rgb[]
  /** Zero precipitation renders transparent so only active weather shows. */
  fadeAtZero: boolean
}

export const METRIC_SCALES: Record<Exclude<HeatmapMetric, 'risk'>, Scale> = {
  wind: { max: 70, unit: 'mph', stops: [[224, 242, 254], [56, 189, 248], [79, 70, 229], [126, 34, 206]], fadeAtZero: false },
  rain: { max: 1.5, unit: 'in/h', stops: [[186, 230, 253], [59, 130, 246], [30, 64, 175], [88, 28, 135]], fadeAtZero: true },
  snow: { max: 4, unit: 'in/h', stops: [[224, 231, 255], [129, 140, 248], [67, 56, 202], [30, 27, 75]], fadeAtZero: true },
}

export function scaleColor(metric: Exclude<HeatmapMetric, 'risk'>, value: number): { rgb: Rgb; alpha: number } {
  const scale = METRIC_SCALES[metric]
  const t = Math.min(Math.max(value / scale.max, 0), 1)
  const position = t * (scale.stops.length - 1)
  const index = Math.min(Math.floor(position), scale.stops.length - 2)
  const local = position - index
  const [a, b] = [scale.stops[index], scale.stops[index + 1]]
  const rgb: Rgb = [0, 1, 2].map((i) => Math.round(a[i] + (b[i] - a[i]) * local)) as Rgb
  const alpha = scale.fadeAtZero ? (value <= 0 ? 0 : 0.35 + 0.65 * Math.sqrt(t)) : 0.5 + 0.5 * t
  return { rgb, alpha }
}

export function scaleGradientCss(metric: Exclude<HeatmapMetric, 'risk'>): string {
  const { stops } = METRIC_SCALES[metric]
  return `linear-gradient(to right, ${stops.map(([r, g, b]) => `rgb(${r} ${g} ${b})`).join(', ')})`
}

export function hexToRgb(hex: string): Rgb {
  const value = Number.parseInt(hex.slice(1), 16)
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255]
}
