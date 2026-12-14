import { z } from 'zod'

import type { AnalysisRequestBody, SamplingInterval } from '../../types/api'

export const SAMPLING_INTERVALS: SamplingInterval[] = [10, 25, 50]
export const MAX_LOAD_WEIGHT_LB = 100_000

/**
 * Client-side validation for fast feedback. The server re-validates every
 * field (including past/future departure limits) and is authoritative.
 */
export const tripFormSchema = z
  .object({
    origin: z.string().trim().min(2, { error: 'Enter an origin (city, address, or "lat, lon").' }).max(200),
    destination: z
      .string()
      .trim()
      .min(2, { error: 'Enter a destination (city, address, or "lat, lon").' })
      .max(200),
    departureLocal: z
      .string()
      .regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/, { error: 'Choose a departure date and time.' }),
    timezone: z.string().min(1, { error: 'Choose a timezone.' }),
    loadWeightLb: z
      .number({ error: 'Enter the load weight in pounds.' })
      .positive({ error: 'Load weight must be greater than 0 lb.' })
      .max(MAX_LOAD_WEIGHT_LB, { error: `Load weight must be at most ${MAX_LOAD_WEIGHT_LB.toLocaleString()} lb.` }),
    samplingIntervalMiles: z.union([z.literal(10), z.literal(25), z.literal(50)]),
  })
  .refine((values) => values.origin.toLowerCase() !== values.destination.toLowerCase(), {
    path: ['destination'],
    error: 'Destination must differ from origin.',
  })

export type TripFormValues = z.infer<typeof tripFormSchema>

export function toRequestBody(values: TripFormValues): AnalysisRequestBody {
  return {
    origin: values.origin.trim(),
    destination: values.destination.trim(),
    departure_datetime: values.departureLocal,
    timezone: values.timezone,
    load_weight_lb: values.loadWeightLb,
    sampling_interval_miles: values.samplingIntervalMiles,
  }
}

/** Maps server field names to form field names for inline error display. */
export const SERVER_FIELD_MAP: Record<string, keyof TripFormValues> = {
  origin: 'origin',
  destination: 'destination',
  departure_datetime: 'departureLocal',
  timezone: 'timezone',
  load_weight_lb: 'loadWeightLb',
  sampling_interval_miles: 'samplingIntervalMiles',
}
