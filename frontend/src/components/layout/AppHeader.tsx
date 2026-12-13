import { useApiHealth } from '../../hooks/useApiHealth'

const STATUS_COPY = {
  checking: { label: 'Checking API…', dot: 'bg-slate-400' },
  online: { label: 'API online', dot: 'bg-emerald-400' },
  offline: { label: 'API unreachable', dot: 'bg-red-400' },
} as const

function LogoMark() {
  return (
    <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
      <rect width="32" height="32" rx="7" className="fill-brand-600" />
      <path
        d="M7 22c3.5 0 4-6 8-6s4.5 6 10 6"
        fill="none"
        stroke="white"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <circle cx="7" cy="22" r="2.2" fill="white" />
      <circle cx="25" cy="22" r="2.2" className="fill-amber-300" />
      <path d="M19 7.5a3.5 3.5 0 0 1 6.6 1.6H25a2 2 0 0 1 0 4h-7a2.5 2.5 0 0 1 1-4.8" fill="white" opacity="0.85" />
    </svg>
  )
}

export function AppHeader() {
  const health = useApiHealth()
  const status = STATUS_COPY[health]
  return (
    <header className="flex h-14 shrink-0 items-center justify-between bg-brand-950 px-4 text-white sm:px-6">
      <div className="flex items-center gap-3">
        <LogoMark />
        <div className="leading-tight">
          <h1 className="text-[15px] font-semibold tracking-tight">Weather-Aware Truck Routing</h1>
          <p className="hidden text-xs text-brand-200 sm:block">Compare routes by forecast risk at your arrival time</p>
        </div>
      </div>
      <div
        className="flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-brand-50"
        role="status"
        aria-live="polite"
      >
        <span className={`h-2 w-2 rounded-full ${status.dot}`} aria-hidden />
        {status.label}
      </div>
    </header>
  )
}
