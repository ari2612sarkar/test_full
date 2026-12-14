/** Timezone helpers for the departure input (wall-clock time in a chosen IANA zone). */

const PREFERRED = [
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Phoenix',
  'America/Los_Angeles',
  'America/Anchorage',
  'Pacific/Honolulu',
  'America/Toronto',
  'America/Mexico_City',
  'Europe/London',
  'UTC',
]

export function browserTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

export function timeZoneOptions(): { preferred: string[]; others: string[] } {
  const supported: string[] =
    typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : PREFERRED
  const preferred = PREFERRED.filter((zone) => zone === 'UTC' || supported.includes(zone))
  const browser = browserTimeZone()
  if (!preferred.includes(browser)) preferred.unshift(browser)
  return { preferred, others: supported.filter((zone) => !preferred.includes(zone)) }
}

function wallClockParts(date: Date, timeZone: string): Record<string, string> {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date)
  return Object.fromEntries(parts.map((part) => [part.type, part.value]))
}

/** Wall-clock `YYYY-MM-DDTHH:mm` for `date` in `timeZone`. */
export function wallClock(date: Date, timeZone: string): string {
  const p = wallClockParts(date, timeZone)
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`
}

/** Human-readable form of a `YYYY-MM-DDTHH:mm` wall-clock value, e.g. "Mon, Dec 14, 2026, 8:00 AM". */
export function describeWallClock(local: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(local)
  if (!match) return local
  const [, year, month, day, hour, minute] = match.map(Number)
  // Format the wall-clock components as-is; no timezone conversion is involved.
  const moment = new Date(Date.UTC(year, month - 1, day, hour, minute))
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC',
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(moment)
}

/** The next whole hour in `timeZone`, formatted for a datetime-local input. */
export function nextWholeHour(timeZone: string, now: Date = new Date()): string {
  const next = new Date(now.getTime() + 60 * 60 * 1000)
  return `${wallClock(next, timeZone).slice(0, 13)}:00`
}

/** True when wall-clock `local` in `timeZone` is earlier than now minus the tolerance. */
export function isInPast(local: string, timeZone: string, toleranceMinutes = 60, now: Date = new Date()): boolean {
  return local < wallClock(new Date(now.getTime() - toleranceMinutes * 60 * 1000), timeZone)
}
