import clsx from 'clsx'
import { ChevronDown, ChevronUp } from 'lucide-react'
import { memo, useEffect, useRef, useState } from 'react'

import type { RouteAnalysis } from '../../types/api'
import { formatNumber, formatTime } from '../../utils/format'
import { RISK_STYLES } from '../../utils/risk'
import { RiskBadge } from '../ui/RiskBadge'

interface CheckpointTableProps {
  route: RouteAnalysis
  selectedCheckpointId: string | null
  timeZone: string
  onSelectCheckpoint: (checkpointId: string) => void
}

export const CheckpointTable = memo(function CheckpointTable({
  route,
  selectedCheckpointId,
  timeZone,
  onSelectCheckpoint,
}: CheckpointTableProps) {
  const [open, setOpen] = useState(true)
  const selectedRow = useRef<HTMLTableRowElement | null>(null)

  useEffect(() => {
    selectedRow.current?.scrollIntoView({ block: 'nearest' })
  }, [selectedCheckpointId])

  return (
    <section className="flex min-h-0 flex-col border-t border-slate-200 bg-white" aria-label="Checkpoints">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex items-center justify-between px-4 py-2 text-left hover:bg-slate-50"
      >
        <span className="text-sm font-semibold text-slate-900">
          {route.label} checkpoints{' '}
          <span className="font-normal text-slate-500">
            ({route.checkpoints.length}) · times in {timeZone.replaceAll('_', ' ')}
          </span>
        </span>
        {open ? <ChevronDown className="h-4 w-4 text-slate-500" /> : <ChevronUp className="h-4 w-4 text-slate-500" />}
      </button>
      {open && (
        <div className="max-h-64 overflow-auto lg:max-h-56">
          <table className="w-full min-w-[640px] text-left text-xs">
            <thead className="sticky top-0 z-10 bg-slate-50 text-[11px] tracking-wide text-slate-500 uppercase">
              <tr>
                <th scope="col" className="px-4 py-2 font-semibold">Mile</th>
                <th scope="col" className="px-2 py-2 font-semibold">ETA</th>
                <th scope="col" className="px-2 py-2 text-right font-semibold">Wind</th>
                <th scope="col" className="px-2 py-2 text-right font-semibold">Rain</th>
                <th scope="col" className="px-2 py-2 text-right font-semibold">Snow</th>
                <th scope="col" className="px-2 py-2 font-semibold">Risk</th>
                <th scope="col" className="px-4 py-2 font-semibold">Forecast hour</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {route.checkpoints.map((checkpoint) => {
                const selected = checkpoint.id === selectedCheckpointId
                const { weather } = checkpoint
                return (
                  <tr
                    key={checkpoint.id}
                    ref={selected ? selectedRow : undefined}
                    onClick={() => onSelectCheckpoint(checkpoint.id)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault()
                        onSelectCheckpoint(checkpoint.id)
                      }
                    }}
                    tabIndex={0}
                    aria-selected={selected}
                    className={clsx(
                      'cursor-pointer tabular-nums outline-none focus-visible:bg-brand-50',
                      selected ? 'bg-brand-50' : 'hover:bg-slate-50',
                    )}
                    style={{ boxShadow: `inset 3px 0 0 ${RISK_STYLES[checkpoint.risk.level].color}` }}
                  >
                    <td className="px-4 py-1.5 font-medium text-slate-900">{checkpoint.distance_miles.toFixed(1)}</td>
                    <td className="px-2 py-1.5 text-slate-700">{formatTime(checkpoint.eta, timeZone)}</td>
                    <td className="px-2 py-1.5 text-right text-slate-700">{formatNumber(weather.wind_speed_mph, 1, 'mph')}</td>
                    <td className="px-2 py-1.5 text-right text-slate-700">{formatNumber(weather.rain_in_per_hr, 2, 'in/h')}</td>
                    <td className="px-2 py-1.5 text-right text-slate-700">{formatNumber(weather.snow_in_per_hr, 2, 'in/h')}</td>
                    <td className="px-2 py-1.5">
                      <RiskBadge level={checkpoint.risk.level} />
                    </td>
                    <td className="px-4 py-1.5 text-slate-500">
                      {weather.status === 'available' ? formatTime(weather.forecast_time, timeZone) : 'Unavailable'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
})
