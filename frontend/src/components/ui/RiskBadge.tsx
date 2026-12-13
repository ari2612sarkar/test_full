import clsx from 'clsx'

import type { RiskLevel } from '../../types/api'
import { RISK_STYLES } from '../../utils/risk'

interface RiskBadgeProps {
  level: RiskLevel
  size?: 'sm' | 'md'
  className?: string
}

export function RiskBadge({ level, size = 'sm', className }: RiskBadgeProps) {
  const style = RISK_STYLES[level]
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full font-semibold whitespace-nowrap ring-1 ring-inset',
        size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs',
        className,
      )}
      style={{ backgroundColor: style.tint, color: '#0f172a', ['--tw-ring-color' as string]: `${style.color}55` }}
    >
      <span aria-hidden className="h-2 w-2 rounded-full" style={{ backgroundColor: style.color }} />
      {style.label}
    </span>
  )
}
