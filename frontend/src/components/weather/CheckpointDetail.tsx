import { ChevronLeft, ChevronRight, X } from 'lucide-react'

import type { Checkpoint, RiskLevel, RouteAnalysis } from '../../types/api'
import { formatDateTime, formatNumber } from '../../utils/format'
import { RiskBadge } from '../ui/RiskBadge'

interface CheckpointDetailProps {
  route: RouteAnalysis
  checkpoint: Checkpoint
  timeZone: string
  onClose: () => void
  onNavigate: (checkpointId: string) => void
}

const KIND_LABEL: Record<Checkpoint['kind'], string> = {
  origin: 'Origin',
  checkpoint: 'Checkpoint',
  destination: 'Destination',
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1.5">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-medium text-slate-900">{children}</dd>
    </div>
  )
}

function Measurement({ value, digits, unit, level }: { value: number | null; digits: number; unit: string; level: RiskLevel }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className="tabular-nums">{formatNumber(value, digits, unit)}</span>
      {value !== null && <RiskBadge level={level} />}
    </span>
  )
}

export function CheckpointDetail({ route, checkpoint, timeZone, onClose, onNavigate }: CheckpointDetailProps) {
  const { weather, risk } = checkpoint
  const index = route.checkpoints.findIndex((cp) => cp.id === checkpoint.id)
  const previous = route.checkpoints[index - 1]
  const next = route.checkpoints[index + 1]
  const available = weather.status === 'available'

  return (
    <section
      className="pointer-events-auto w-full rounded-lg border border-slate-200 bg-white text-sm shadow-xl"
      aria-label="Checkpoint details"
    >
      <header className="flex items-start justify-between gap-2 border-b border-slate-100 px-4 py-3">
        <div>
          <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
            {route.label} · {KIND_LABEL[checkpoint.kind]} {checkpoint.kind === 'checkpoint' ? checkpoint.index : ''}
          </p>
          <p className="mt-0.5 text-base font-semibold text-slate-900">Mile {checkpoint.distance_miles.toFixed(1)}</p>
        </div>
        <div className="flex items-center gap-1">
          <RiskBadge level={risk.level} size="md" />
          <button
            type="button"
            onClick={onClose}
            className="ml-1 rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            aria-label="Close checkpoint details"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </header>

      <dl className="divide-y divide-slate-100 px-4 py-1">
        <Row label="Estimated arrival">{formatDateTime(checkpoint.eta, timeZone)}</Row>
        <Row label="Forecast hour used">{formatDateTime(weather.forecast_time, timeZone)}</Row>
        <Row label="Wind speed">
          <Measurement value={weather.wind_speed_mph} digits={1} unit="mph" level={risk.wind_level} />
        </Row>
        <Row label="Rain intensity">
          <Measurement value={weather.rain_in_per_hr} digits={2} unit="in/h" level={risk.rain_level} />
        </Row>
        <Row label="Snowfall intensity">
          <Measurement value={weather.snow_in_per_hr} digits={2} unit="in/h" level={risk.snow_level} />
        </Row>
        <Row label="Weather-only risk">
          <RiskBadge level={risk.weather_level} />
        </Row>
        <Row label="Load-adjusted wind risk">
          <RiskBadge level={risk.load_adjusted_wind_level} />
        </Row>
        <Row label="Checkpoint risk">
          <RiskBadge level={risk.level} />
        </Row>
        <Row label="Data">
          {available ? (
            <span className="text-emerald-700">Forecast available</span>
          ) : (
            <span className="text-amber-700">{weather.unavailable_message ?? 'Forecast unavailable'}</span>
          )}
        </Row>
      </dl>

      {risk.load_rule && (
        <p className="mx-4 mb-2 rounded-md bg-red-50 px-3 py-2 text-xs text-red-800">
          Load rule applied: {risk.load_rule.description}.
        </p>
      )}
      {available && risk.level !== 'UNKNOWN' && risk.level !== 'LOW' && (
        <p className="mx-4 mb-2 text-xs text-slate-500">Driven by: {risk.drivers.join(', ')}.</p>
      )}

      <footer className="flex items-center justify-between border-t border-slate-100 px-2 py-1.5">
        <button
          type="button"
          disabled={!previous}
          onClick={() => previous && onNavigate(previous.id)}
          className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
        >
          <ChevronLeft className="h-3.5 w-3.5" aria-hidden /> Previous
        </button>
        <span className="text-[11px] text-slate-400 tabular-nums">
          {checkpoint.lat.toFixed(4)}, {checkpoint.lon.toFixed(4)}
        </span>
        <button
          type="button"
          disabled={!next}
          onClick={() => next && onNavigate(next.id)}
          className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
        >
          Next <ChevronRight className="h-3.5 w-3.5" aria-hidden />
        </button>
      </footer>
    </section>
  )
}
