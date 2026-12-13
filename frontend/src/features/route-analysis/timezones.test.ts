import { describe, expect, it } from 'vitest'

import { describeWallClock, isInPast, nextWholeHour, wallClock } from './timezones'

describe('timezone helpers', () => {
  const now = new Date('2026-12-14T15:20:00Z')

  it('formats wall-clock time in the requested zone', () => {
    expect(wallClock(now, 'America/Denver')).toBe('2026-12-14T08:20')
    expect(wallClock(now, 'Asia/Kolkata')).toBe('2026-12-14T20:50')
  })

  it('suggests the next whole hour', () => {
    expect(nextWholeHour('America/Chicago', now)).toBe('2026-12-14T10:00')
  })

  it('treats departures more than an hour ago as past', () => {
    expect(isInPast('2026-12-14T07:00', 'America/Denver', 60, now)).toBe(true)
    expect(isInPast('2026-12-14T07:30', 'America/Denver', 60, now)).toBe(false)
    expect(isInPast('2026-12-14T09:00', 'America/Denver', 60, now)).toBe(false)
  })

  it('describes a wall-clock value without shifting it', () => {
    expect(describeWallClock('2026-12-14T08:00')).toBe('Mon, Dec 14, 2026, 8:00 AM')
    expect(describeWallClock('not a date')).toBe('not a date')
  })
})
