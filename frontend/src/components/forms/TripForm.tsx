import { zodResolver } from '@hookform/resolvers/zod'
import clsx from 'clsx'
import { ArrowDownUp, CalendarClock, MapPin, Navigation, Pencil, Route, Weight } from 'lucide-react'
import { useEffect, useMemo } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import {
  SAMPLING_INTERVALS,
  SERVER_FIELD_MAP,
  toRequestBody,
  tripFormSchema,
  type TripFormValues,
} from '../../features/route-analysis/schema'
import {
  browserTimeZone,
  describeWallClock,
  isInPast,
  nextWholeHour,
  timeZoneOptions,
} from '../../features/route-analysis/timezones'
import type { AnalysisRequestBody } from '../../types/api'
import { formatPounds } from '../../utils/format'
import { Spinner } from '../ui/Spinner'

interface TripFormProps {
  onSubmit: (body: AnalysisRequestBody) => void
  isSubmitting: boolean
  serverFieldErrors: Record<string, string>
  collapsed: boolean
  onExpand: () => void
}

function defaultValues(): TripFormValues {
  const timezone = browserTimeZone()
  return {
    origin: '',
    destination: '',
    departureLocal: nextWholeHour(timezone),
    timezone,
    loadWeightLb: 35_000,
    samplingIntervalMiles: 25,
  }
}

export function TripForm({ onSubmit, isSubmitting, serverFieldErrors, collapsed, onExpand }: TripFormProps) {
  const zones = useMemo(() => timeZoneOptions(), [])
  const {
    register,
    handleSubmit,
    setError,
    setValue,
    getValues,
    control,
    formState: { errors },
  } = useForm<TripFormValues>({
    resolver: zodResolver(tripFormSchema),
    defaultValues: defaultValues(),
    mode: 'onTouched',
  })

  useEffect(() => {
    for (const [serverField, message] of Object.entries(serverFieldErrors)) {
      const field = SERVER_FIELD_MAP[serverField]
      if (field) setError(field, { type: 'server', message })
    }
  }, [serverFieldErrors, setError])

  const submit = handleSubmit((values) => {
    // Quick local sanity check; the server enforces the exact limits.
    if (isInPast(values.departureLocal, values.timezone)) {
      setError('departureLocal', { type: 'validate', message: 'Departure time is in the past.' })
      return
    }
    onSubmit(toRequestBody(values))
  })

  const swap = () => {
    const { origin, destination } = getValues()
    setValue('origin', destination, { shouldValidate: Boolean(destination) })
    setValue('destination', origin, { shouldValidate: Boolean(origin) })
  }

  const fillExample = () => {
    setValue('origin', 'Chicago, IL', { shouldValidate: true })
    setValue('destination', 'New York, NY', { shouldValidate: true })
  }

  const interval = useWatch({ control, name: 'samplingIntervalMiles' })

  if (collapsed) {
    const values = getValues()
    return (
      <section className="panel p-4" aria-label="Trip summary">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 text-sm">
            <p className="truncate font-semibold text-slate-900">
              {values.origin} <span className="text-slate-400">→</span> {values.destination}
            </p>
            <p className="mt-1 text-xs text-slate-600">
              Departs {describeWallClock(values.departureLocal)} ({values.timezone}) ·{' '}
              {formatPounds(values.loadWeightLb)} · every {values.samplingIntervalMiles} mi
            </p>
          </div>
          <button
            type="button"
            onClick={onExpand}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Pencil className="h-3.5 w-3.5" aria-hidden /> Edit trip
          </button>
        </div>
      </section>
    )
  }

  return (
    <form onSubmit={submit} noValidate className="panel p-4" aria-label="Trip details">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-900">Plan a trip</h2>
        <button type="button" onClick={fillExample} className="text-xs font-medium text-brand-600 hover:underline">
          Use example route
        </button>
      </div>

      <div className="relative space-y-3">
        <div>
          <label htmlFor="origin" className="field-label">
            Origin
          </label>
          <div className="relative">
            <Navigation className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" aria-hidden />
            <input
              id="origin"
              className="field-input pl-9"
              placeholder="City, address, or lat, lon"
              autoComplete="off"
              aria-invalid={errors.origin ? 'true' : 'false'}
              aria-describedby={errors.origin ? 'origin-error' : undefined}
              {...register('origin')}
            />
          </div>
          {errors.origin && (
            <p id="origin-error" className="field-error">
              {errors.origin.message}
            </p>
          )}
        </div>

        <button
          type="button"
          onClick={swap}
          className="absolute top-[52px] right-2 z-10 rounded-full border border-slate-300 bg-white p-1 text-slate-500 shadow-sm hover:text-brand-700"
          aria-label="Swap origin and destination"
          title="Swap origin and destination"
        >
          <ArrowDownUp className="h-3.5 w-3.5" aria-hidden />
        </button>

        <div>
          <label htmlFor="destination" className="field-label">
            Destination
          </label>
          <div className="relative">
            <MapPin className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" aria-hidden />
            <input
              id="destination"
              className="field-input pl-9"
              placeholder="City, address, or lat, lon"
              autoComplete="off"
              aria-invalid={errors.destination ? 'true' : 'false'}
              aria-describedby={errors.destination ? 'destination-error' : undefined}
              {...register('destination')}
            />
          </div>
          {errors.destination && (
            <p id="destination-error" className="field-error">
              {errors.destination.message}
            </p>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-1">
          <div>
            <label htmlFor="departureLocal" className="field-label">
              Departure (local)
            </label>
            <div className="relative">
              <CalendarClock
                className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400"
                aria-hidden
              />
              <input
                id="departureLocal"
                type="datetime-local"
                className="field-input pl-9"
                aria-invalid={errors.departureLocal ? 'true' : 'false'}
                aria-describedby="departure-help"
                {...register('departureLocal')}
              />
            </div>
            {errors.departureLocal && <p className="field-error">{errors.departureLocal.message}</p>}
          </div>
          <div>
            <label htmlFor="timezone" className="field-label">
              Origin timezone
            </label>
            <select
              id="timezone"
              className="field-input"
              aria-invalid={errors.timezone ? 'true' : 'false'}
              {...register('timezone')}
            >
              <optgroup label="Common">
                {zones.preferred.map((zone) => (
                  <option key={zone} value={zone}>
                    {zone.replaceAll('_', ' ')}
                  </option>
                ))}
              </optgroup>
              <optgroup label="All timezones">
                {zones.others.map((zone) => (
                  <option key={zone} value={zone}>
                    {zone.replaceAll('_', ' ')}
                  </option>
                ))}
              </optgroup>
            </select>
            {errors.timezone && <p className="field-error">{errors.timezone.message}</p>}
          </div>
        </div>
        <p id="departure-help" className="-mt-1 text-xs text-slate-500">
          Departure and every ETA are shown in this timezone.
        </p>

        <div>
          <label htmlFor="loadWeightLb" className="field-label">
            Load weight
          </label>
          <div className="relative">
            <Weight className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" aria-hidden />
            <input
              id="loadWeightLb"
              type="number"
              inputMode="numeric"
              min={1}
              step={100}
              className="field-input pr-10 pl-9"
              aria-invalid={errors.loadWeightLb ? 'true' : 'false'}
              aria-describedby={errors.loadWeightLb ? 'load-error' : undefined}
              {...register('loadWeightLb', { valueAsNumber: true })}
            />
            <span className="pointer-events-none absolute top-2 right-3 text-sm text-slate-500">lb</span>
          </div>
          {errors.loadWeightLb && (
            <p id="load-error" className="field-error">
              {errors.loadWeightLb.message}
            </p>
          )}
        </div>

        <fieldset>
          <legend className="field-label">Weather checkpoint every</legend>
          <div className="grid grid-cols-3 gap-1 rounded-md bg-slate-100 p-1" role="radiogroup">
            {SAMPLING_INTERVALS.map((value) => (
              <label
                key={value}
                className={clsx(
                  'flex cursor-pointer items-center justify-center rounded px-2 py-1.5 text-sm font-semibold transition-colors',
                  'has-focus-visible:outline-2 has-focus-visible:outline-brand-500',
                  interval === value ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-600 hover:text-slate-900',
                )}
              >
                {/* Controlled: react-hook-form ignores setValueAs on radios and would store a string. */}
                <input
                  type="radio"
                  name="samplingIntervalMiles"
                  value={value}
                  checked={interval === value}
                  onChange={() => setValue('samplingIntervalMiles', value, { shouldDirty: true, shouldValidate: true })}
                  className="sr-only"
                />
                {value} mi
              </label>
            ))}
          </div>
          {errors.samplingIntervalMiles && <p className="field-error">{errors.samplingIntervalMiles.message}</p>}
        </fieldset>
      </div>

      <button
        type="submit"
        disabled={isSubmitting}
        className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-md bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-800 disabled:cursor-wait disabled:bg-brand-500"
      >
        {isSubmitting ? <Spinner className="h-4 w-4" /> : <Route className="h-4 w-4" aria-hidden />}
        {isSubmitting ? 'Analyzing routes…' : 'Analyze routes'}
      </button>
    </form>
  )
}
