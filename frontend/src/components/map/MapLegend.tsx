import { ChevronDown, ChevronUp } from 'lucide-react'
import { useState } from 'react'

import { type HeatmapMetric, METRIC_SCALES, scaleGradientCss } from '../../utils/colorScales'
import { RISK_ORDER, RISK_STYLES } from '../../utils/risk'

const METRIC_TITLES: Record<Exclude<HeatmapMetric, 'risk'>, string> = {
  wind: 'Wind speed',
  rain: 'Rain intensity',
  snow: 'Snowfall intensity',
}

export function MapLegend({ metric, heatmapEnabled }: { metric: HeatmapMetric; heatmapEnabled: boolean }) {
  const [open, setOpen] = useState(true)
  return (
    <div className="pointer-events-auto w-44 rounded-lg border border-slate-200 bg-white/95 text-xs shadow-md backdrop-blur-sm">
      <button
        type="button"
        className="flex w-full items-center justify-between px-3 py-2 font-semibold text-slate-800"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        Legend
        {open ? <ChevronDown className="h-3.5 w-3.5" aria-hidden /> : <ChevronUp className="h-3.5 w-3.5" aria-hidden />}
      </button>
      {open && (
        <div className="space-y-3 border-t border-slate-100 px-3 pt-2 pb-3">
          <div>
            <p className="mb-1.5 font-medium text-slate-500">Checkpoint risk</p>
            <ul className="space-y-1">
              {RISK_ORDER.map((level) => (
                <li key={level} className="flex items-center gap-2 whitespace-nowrap text-slate-700">
                  <span
                    className="h-3 w-3 rounded-full ring-1 ring-black/10"
                    style={{ backgroundColor: RISK_STYLES[level].color }}
                    aria-hidden
                  />
                  {RISK_STYLES[level].label}
                  {level === 'UNKNOWN' && <span className="-ml-1 text-slate-400">(no forecast)</span>}
                </li>
              ))}
            </ul>
          </div>
          {heatmapEnabled && metric !== 'risk' && (
            <div>
              <p className="mb-1.5 font-medium text-slate-500">Heatmap · {METRIC_TITLES[metric]}</p>
              <div className="h-2.5 rounded-full" style={{ background: scaleGradientCss(metric) }} aria-hidden />
              <div className="mt-1 flex justify-between text-[11px] text-slate-500">
                <span>0</span>
                <span>
                  {METRIC_SCALES[metric].max}+ {METRIC_SCALES[metric].unit}
                </span>
              </div>
            </div>
          )}
          {heatmapEnabled && (
            <p className="flex items-center gap-2 text-slate-500">
              <span
                className="h-3 w-3 rounded-full border border-slate-400"
                style={{ background: 'repeating-linear-gradient(135deg,#94a3b8 0 2px,transparent 2px 5px)' }}
                aria-hidden
              />
              Hatched: forecast unavailable
            </p>
          )}
        </div>
      )}
    </div>
  )
}
