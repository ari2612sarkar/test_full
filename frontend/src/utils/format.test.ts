import { describe, expect, it } from 'vitest'

import { formatDateTime, formatDuration, formatMiles, formatNumber, formatPounds, timeZoneAbbreviation } from './format'

describe('format', () => {
  it('renders times in the trip timezone with its abbreviation', () => {
    expect(formatDateTime('2026-12-14T15:00:00Z', 'America/Denver')).toBe('Mon, Dec 14, 8:00 AM MST')
    expect(formatDateTime('2026-07-14T15:00:00Z', 'America/Denver')).toBe('Tue, Jul 14, 9:00 AM MDT')
    expect(timeZoneAbbreviation('2026-12-14T15:00:00Z', 'America/New_York')).toBe('EST')
  })

  it('formats durations in hours and minutes', () => {
    expect(formatDuration(59 * 60)).toBe('59 min')
    expect(formatDuration(8 * 3600 + 33 * 60 + 20)).toBe('8 h 33 min')
    expect(formatDuration(3600 + 5 * 60)).toBe('1 h 05 min')
  })

  it('formats distances, measurements and weights', () => {
    expect(formatMiles(1234.56)).toBe('1,234.6 mi')
    expect(formatNumber(0.125, 2, 'in/h')).toBe('0.13 in/h')
    expect(formatNumber(null, 2, 'in/h')).toBe('—')
    expect(formatPounds(35000)).toBe('35,000 lb')
  })
})
