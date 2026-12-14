import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { TripForm } from './TripForm'

function setup(overrides: Partial<Parameters<typeof TripForm>[0]> = {}) {
  const onSubmit = vi.fn()
  const user = userEvent.setup()
  const utils = render(
    <TripForm
      onSubmit={onSubmit}
      isSubmitting={false}
      serverFieldErrors={{}}
      collapsed={false}
      onExpand={() => undefined}
      {...overrides}
    />,
  )
  return { ...utils, onSubmit, user }
}

describe('TripForm', () => {
  it('shows inline errors and does not submit an incomplete trip', async () => {
    const { onSubmit, user } = setup()
    await user.click(screen.getByRole('button', { name: /analyze routes/i }))
    expect(await screen.findByText(/enter an origin/i)).toBeInTheDocument()
    expect(screen.getByText(/enter a destination/i)).toBeInTheDocument()
    expect(screen.getByLabelText('Origin')).toHaveAttribute('aria-invalid', 'true')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('submits the trip in the API contract shape', async () => {
    const { onSubmit, user } = setup()
    await user.type(screen.getByLabelText('Origin'), 'Salt Lake City, UT')
    await user.type(screen.getByLabelText('Destination'), 'Denver, CO')
    const weight = screen.getByLabelText(/load weight/i)
    await user.clear(weight)
    await user.type(weight, '42000')
    await user.click(screen.getByRole('radio', { name: '10 mi' }))
    await user.click(screen.getByRole('button', { name: /analyze routes/i }))

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
    expect(onSubmit.mock.calls[0][0]).toMatchObject({
      origin: 'Salt Lake City, UT',
      destination: 'Denver, CO',
      load_weight_lb: 42000,
      sampling_interval_miles: 10,
    })
    expect(onSubmit.mock.calls[0][0].departure_datetime).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
  })

  it('rejects a load above the maximum', async () => {
    const { onSubmit, user } = setup()
    await user.click(screen.getByRole('button', { name: /use example route/i }))
    const weight = screen.getByLabelText(/load weight/i)
    await user.clear(weight)
    await user.type(weight, '150000')
    await user.click(screen.getByRole('button', { name: /analyze routes/i }))
    expect(await screen.findByText(/at most 100,000 lb/i)).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('swaps origin and destination', async () => {
    const { user } = setup()
    await user.type(screen.getByLabelText('Origin'), 'Reno, NV')
    await user.type(screen.getByLabelText('Destination'), 'Boise, ID')
    await user.click(screen.getByRole('button', { name: /swap origin and destination/i }))
    expect(screen.getByLabelText('Origin')).toHaveValue('Boise, ID')
    expect(screen.getByLabelText('Destination')).toHaveValue('Reno, NV')
  })

  it('shows server-side field errors next to the matching input', async () => {
    setup({ serverFieldErrors: { origin: 'No location found for "Atlantis".' } })
    expect(await screen.findByText('No location found for "Atlantis".')).toBeInTheDocument()
  })

  it('disables submission while an analysis is running', () => {
    setup({ isSubmitting: true })
    expect(screen.getByRole('button', { name: /analyzing/i })).toBeDisabled()
  })
})
