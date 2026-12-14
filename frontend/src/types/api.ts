/**
 * Types for the Django API contract (`/api/v1`). Field names carry their units
 * (`_miles`, `_mph`, `_in_per_hr`, `_seconds`); times are ISO 8601 strings with
 * an offset in the trip's timezone.
 */

export const RISK_LEVELS = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL'] as const
export type KnownRiskLevel = (typeof RISK_LEVELS)[number]
export type RiskLevel = KnownRiskLevel | 'UNKNOWN'

export type SamplingInterval = 10 | 25 | 50

export interface AnalysisRequestBody {
  origin: string
  destination: string
  /** Wall-clock time without offset, interpreted in `timezone` by the server. */
  departure_datetime: string
  timezone: string
  load_weight_lb: number
  sampling_interval_miles: SamplingInterval
}

export interface Place {
  query: string
  label: string
  lat: number
  lon: number
}

export interface CheckpointWeather {
  status: 'available' | 'unavailable'
  unavailable_reason: string | null
  unavailable_message: string | null
  requested_time: string
  forecast_time: string
  wind_speed_mph: number | null
  rain_in_per_hr: number | null
  snow_in_per_hr: number | null
}

export interface CheckpointRisk {
  level: RiskLevel
  weather_level: RiskLevel
  wind_level: RiskLevel
  load_adjusted_wind_level: RiskLevel
  rain_level: RiskLevel
  snow_level: RiskLevel
  load_rule: { id: string; description: string } | null
  drivers: Array<'wind' | 'rain' | 'snow' | 'load'>
}

export interface Checkpoint {
  id: string
  index: number
  kind: 'origin' | 'checkpoint' | 'destination'
  lat: number
  lon: number
  distance_miles: number
  covered_miles: number
  elapsed_seconds: number
  eta: string
  weather: CheckpointWeather
  risk: CheckpointRisk
}

export interface RouteRiskSummary {
  overall_level: RiskLevel
  miles_by_level: Record<RiskLevel, number>
  average_risk_score: number | null
  weather_coverage_ratio: number
}

export interface RouteAnalysis {
  id: string
  label: string
  provider_rank: number
  via: string | null
  distance_miles: number
  duration_seconds: number
  departure_time: string
  arrival_time: string
  /** [lat, lon] pairs, simplified for display. */
  geometry: Array<[number, number]>
  risk_summary: RouteRiskSummary
  checkpoints: Checkpoint[]
}

export type CriterionKey = 'no_travel_miles' | 'severe_miles' | 'high_miles' | 'average_risk' | 'travel_time'

export interface Recommendation {
  status: 'recommended' | 'insufficient_data'
  recommended_route_id: string | null
  reasons: string[]
  criteria: Array<{ key: CriterionKey; label: string; better: string }>
  ranking: Array<{
    route_id: string
    rank: number
    values: Record<CriterionKey, number>
    deciding_criterion: CriterionKey | null
    explanation: string
  }>
}

export interface CorridorHeatmap {
  hour_offsets: number[]
  times: string[]
  forecast_times: string[]
  hours_with_data: number[]
  points: Array<[number, number]>
  /** [point][hour] risk score 0–4 (Low…No Travel) or null when unavailable. */
  risk: Array<Array<number | null>>
  wind_speed_mph: Array<Array<number | null>>
  rain_in_per_hr: Array<Array<number | null>>
  snow_in_per_hr: Array<Array<number | null>>
}

export interface RiskRules {
  levels: Array<{ key: KnownRiskLevel; label: string; score: number }>
  wind_mph: Array<{ level: KnownRiskLevel; range: string }>
  rain_in_per_hr: Array<{ level: KnownRiskLevel; range: string }>
  snow_in_per_hr: Array<{ level: KnownRiskLevel; range: string }>
  load_rules: Array<{ id: string; description: string; level: KnownRiskLevel }>
}

export interface AnalysisWarning {
  code: string
  message: string
  route_id: string | null
}

export interface AnalysisResponse {
  analysis: {
    id: string
    generated_at: string
    origin: Place
    destination: Place
    departure: { local: string; utc: string; timezone: string }
    load_weight_lb: number
    sampling_interval_miles: SamplingInterval
    requested_route_count: number
    returned_route_count: number
    units: Record<string, string>
    providers: {
      routing: { name: string; profile: string; attribution: string }
      weather: { name: string; attribution: string; forecast_available_until: string; time_matching: string }
    }
  }
  recommended_route_id: string | null
  recommendation: Recommendation
  routes: RouteAnalysis[]
  heatmap: CorridorHeatmap
  risk_rules: RiskRules
  warnings: AnalysisWarning[]
}

export interface HealthResponse {
  status: 'ok'
  version: string
  time: string
  providers: Record<string, string>
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    field?: string
    fields?: Record<string, string[] | string>
    retry_after_seconds?: number
  }
}
