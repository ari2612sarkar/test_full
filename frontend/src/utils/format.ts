/** Display formatting. Times are always rendered in the trip's timezone. */

const formatterCache = new Map<string, Intl.DateTimeFormat>()

function formatter(timeZone: string, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  const key = `${timeZone}|${JSON.stringify(options)}`
  let cached = formatterCache.get(key)
  if (!cached) {
    cached = new Intl.DateTimeFormat('en-US', { timeZone, ...options })
    formatterCache.set(key, cached)
  }
  return cached
}

export function formatDateTime(iso: string, timeZone: string): string {
  return formatter(timeZone, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }).format(new Date(iso))
}

export function formatTime(iso: string, timeZone: string): string {
  return formatter(timeZone, { weekday: 'short', hour: 'numeric', minute: '2-digit' }).format(new Date(iso))
}

export function timeZoneAbbreviation(iso: string, timeZone: string): string {
  const parts = formatter(timeZone, { timeZoneName: 'short' }).formatToParts(new Date(iso))
  return parts.find((part) => part.type === 'timeZoneName')?.value ?? timeZone
}

export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / 60)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours === 0) return `${minutes} min`
  return `${hours} h ${String(minutes).padStart(2, '0')} min`
}

export function formatMiles(miles: number, digits = 1): string {
  return `${miles.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })} mi`
}

export function formatNumber(value: number | null | undefined, digits: number, unit: string): string {
  if (value === null || value === undefined) return '—'
  return `${value.toFixed(digits)} ${unit}`
}

export function formatPounds(pounds: number): string {
  return `${pounds.toLocaleString('en-US', { maximumFractionDigits: 0 })} lb`
}
