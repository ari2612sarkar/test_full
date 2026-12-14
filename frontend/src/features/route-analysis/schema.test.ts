import { describe, expect, it } from 'vitest'

import { type TripFormValues, toRequestBody, tripFormSchema } from './schema'

const valid: TripFormValues = {
  origin: 'Chicago, IL',
  destination: 'New York, NY',
  departureLocal: '2026-12-14T08:00',
  timezone: 'America/Chicago',
  loadWeightLb: 35_000,
  samplingIntervalMiles: 25,
}

function issues(values: Partial<Record<keyof TripFormValues, unknown>>) {
  const result = tripFormSchema.safeParse({ ...valid, ...values })
  return result.success ? {} : Object.fromEntries(result.error.issues.map((i) => [i.path.join('.'), i.message]))
}

describe('tripFormSchema', () => {
  it('accepts a complete trip', () => {
    expect(tripFormSchema.safeParse(valid).success).toBe(true)
  })

  it('requires origin and destination', () => {
    expect(issues({ origin: ' ' })).toHaveProperty('origin')
    expect(issues({ destination: '' })).toHaveProperty('destination')
  })

  it('rejects identical origin and destination, ignoring case and whitespace', () => {
    expect(issues({ destination: '  chicago, il ' })).toEqual({ destination: 'Destination must differ from origin.' })
  })

  it.each([0, -1, 100_001, Number.NaN])('rejects load weight %s', (weight) => {
    expect(issues({ loadWeightLb: weight })).toHaveProperty('loadWeightLb')
  })

  it('accepts the maximum load weight', () => {
    expect(issues({ loadWeightLb: 100_000 })).toEqual({})
  })

  it.each([10, 25, 50])('accepts a %s mile sampling interval', (interval) => {
    expect(issues({ samplingIntervalMiles: interval })).toEqual({})
  })

  it('rejects sampling intervals outside 10, 25 and 50 miles', () => {
    expect(issues({ samplingIntervalMiles: 15 })).toHaveProperty('samplingIntervalMiles')
  })

  it('requires a full date and time', () => {
    expect(issues({ departureLocal: '2026-12-14' })).toHaveProperty('departureLocal')
  })
})

describe('toRequestBody', () => {
  it('maps form values to the API contract', () => {
    expect(toRequestBody({ ...valid, origin: '  Chicago, IL ' })).toEqual({
      origin: 'Chicago, IL',
      destination: 'New York, NY',
      departure_datetime: '2026-12-14T08:00',
      timezone: 'America/Chicago',
      load_weight_lb: 35_000,
      sampling_interval_miles: 25,
    })
  })
})
