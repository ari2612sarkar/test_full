import type { RiskLevel } from '../types/api'

/**
 * Presentation of risk levels only. Thresholds live exclusively in the
 * backend risk engine; the UI never classifies weather itself.
 */
export interface RiskStyle {
  label: string
  color: string
  /** Text colour that stays readable on `color`. */
  onColor: string
  /** Light tint for badges and table rows. */
  tint: string
  score: number | null
}

export const RISK_STYLES: Record<RiskLevel, RiskStyle> = {
  LOW: { label: 'Low', color: '#16a34a', onColor: '#ffffff', tint: '#dcfce7', score: 0 },
  MODERATE: { label: 'Moderate', color: '#eab308', onColor: '#1f2937', tint: '#fef9c3', score: 1 },
  HIGH: { label: 'High', color: '#f97316', onColor: '#ffffff', tint: '#ffedd5', score: 2 },
  SEVERE: { label: 'Severe', color: '#dc2626', onColor: '#ffffff', tint: '#fee2e2', score: 3 },
  NO_TRAVEL: { label: 'No Travel', color: '#7f1d1d', onColor: '#ffffff', tint: '#fecaca', score: 4 },
  UNKNOWN: { label: 'Unknown', color: '#94a3b8', onColor: '#0f172a', tint: '#f1f5f9', score: null },
}

export const RISK_ORDER: RiskLevel[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL', 'UNKNOWN']

const SCORE_TO_LEVEL: RiskLevel[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

export function levelFromScore(score: number | null | undefined): RiskLevel {
  if (score === null || score === undefined) return 'UNKNOWN'
  return SCORE_TO_LEVEL[score] ?? 'UNKNOWN'
}
