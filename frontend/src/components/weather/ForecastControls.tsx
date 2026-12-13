import clsx from 'clsx'
import { Layers, Pause, Play } from 'lucide-react'
import { useEffect, useId } from 'react'

import type { CorridorHeatmap } from '../../types/api'
import type { HeatmapMetric } from '../../utils/colorScales'
import { formatDateTime } from '../../utils/format'
import type { TruckPosition } from '../../utils/truckPosition'

const METRICS: Array<{ key: HeatmapMetric; label: string }> = [
  { key: 'risk', label: 'Risk' },
  { key: 'wind', label: 'Wind' },
  { key: 'rain', label: 'Rain' },
  { key: 'snow', label: 'Snow' },
]

const PLAY_STEP_MS = 650

interface ForecastControlsProps {
  heatmap: CorridorHeatmap
  timeZone: string
  hour: number
  onHourChange: (hour: number) => void
  metric: HeatmapMetric
  onMetricChange: (metric: HeatmapMetric) => void
  enabled: boolean
  onEnabledChange: (enabled: boolean) => void
  playing: boolean
  onPlayingChange: (playing: boolean) => void
  truck: { routeLabel: string; position: TruckPosition } | null
}

function truckText(truck: NonNullable<ForecastControlsProps['truck']>): string {
  const { position, routeLabel } = truck
  if (position.state === 'before_departure') return `${routeLabel}: not yet departed`
  if (position.state === 'arrived') return `${routeLabel}: arrived at destination`
  return `${routeLabel}: truck near mile ${position.distanceMiles.toFixed(0)}`
}

/**
 * 0–48 h forecast slider. Hour h means "departure + h hours"; every corridor
 * point shows the forecast valid at that same absolute time. Frames are already
 * loaded, so moving the slider never makes a network request.
 */
export function ForecastControls(props: ForecastControlsProps) {
  const { heatmap, timeZone, hour, onHourChange, metric, onMetricChange, enabled, onEnabledChange } = props
  const { playing, onPlayingChange, truck } = props
  const sliderId = useId()
  const maxHour = heatmap.hour_offsets[heatmap.hour_offsets.length - 1] ?? 48
  const hasData = heatmap.hours_with_data.includes(hour)
  const timeLabel = formatDateTime(heatmap.times[hour], timeZone)

  useEffect(() => {
    if (!playing) return
    const timer = window.setInterval(() => {
      onHourChange(hour >= maxHour ? 0 : hour + 1)
    }, PLAY_STEP_MS)
    return () => window.clearInterval(timer)
  }, [playing, hour, maxHour, onHourChange])

  return (
    <div className="pointer-events-auto w-full rounded-lg border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onEnabledChange(!enabled)}
            aria-pressed={enabled}
            className={clsx(
              'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold',
              enabled ? 'bg-brand-700 text-white' : 'border border-slate-300 text-slate-700 hover:bg-slate-50',
            )}
          >
            <Layers className="h-3.5 w-3.5" aria-hidden />
            Weather heatmap
          </button>
          <div className="flex rounded-md bg-slate-100 p-0.5" role="group" aria-label="Heatmap metric">
            {METRICS.map((item) => (
              <button
                key={item.key}
                type="button"
                disabled={!enabled}
                aria-pressed={metric === item.key}
                onClick={() => onMetricChange(item.key)}
                className={clsx(
                  'rounded px-2 py-1 text-xs font-semibold disabled:opacity-40',
                  metric === item.key ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-600 hover:text-slate-900',
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
        {truck && <p className="text-xs text-slate-600">{truckText(truck)}</p>}
      </div>

      <div className="mt-3 flex items-center gap-3">
        <button
          type="button"
          onClick={() => onPlayingChange(!playing)}
          className="rounded-full bg-brand-700 p-2 text-white shadow-sm hover:bg-brand-800"
          aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
        >
          {playing ? <Pause className="h-3.5 w-3.5" aria-hidden /> : <Play className="h-3.5 w-3.5" aria-hidden />}
        </button>
        <div className="flex-1">
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor={sliderId} className="text-xs font-semibold text-slate-800">
              Forecast: departure +{hour} h
            </label>
            <span className="text-xs text-slate-600 tabular-nums">{timeLabel}</span>
          </div>
          <input
            id={sliderId}
            type="range"
            min={0}
            max={maxHour}
            step={1}
            value={hour}
            onChange={(event) => onHourChange(Number(event.target.value))}
            aria-valuetext={`Departure plus ${hour} hours, ${timeLabel}`}
            className="forecast-range mt-1.5"
          />
          <div className="mt-0.5 flex justify-between text-[10px] text-slate-400 tabular-nums" aria-hidden>
            {[0, 12, 24, 36, 48].map((tick) => (
              <span key={tick}>+{tick}h</span>
            ))}
          </div>
        </div>
      </div>
      {!hasData && (
        <p className="mt-2 rounded bg-amber-50 px-2 py-1 text-xs text-amber-800" role="status">
          No forecast data is available for this hour; affected areas are hatched.
        </p>
      )}
    </div>
  )
}
