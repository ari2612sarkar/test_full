import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import fixture from '../../../e2e/fixtures/analysis.json'
import { ApiError } from '../../services/apiClient'
import type { AnalysisResponse } from '../../types/api'
import { AnalysisError } from './AnalysisStatus'
import { RecommendationCard } from './RecommendationCard'
import { WarningsList } from './WarningsList'

const analysis = fixture as unknown as AnalysisResponse

describe('RecommendationCard', () => {
  it('names the recommended route and explains the ranking', () => {
    render(<RecommendationCard data={analysis} />)
    const card = screen.getByRole('region', { name: /recommend/i })
    const recommended = analysis.routes.find((route) => route.id === analysis.recommended_route_id)!
    expect(within(card).getByText(recommended.label)).toBeInTheDocument()
    for (const reason of analysis.recommendation.reasons) {
      expect(within(card).getByText(reason)).toBeInTheDocument()
    }
  })

  it('explains when no route can be recommended', () => {
    const data: AnalysisResponse = {
      ...analysis,
      recommended_route_id: null,
      recommendation: { ...analysis.recommendation, status: 'insufficient_data', reasons: [] },
    }
    render(<RecommendationCard data={data} />)
    expect(screen.getByRole('region', { name: /recommend/i })).toHaveTextContent(/no recommendation available/i)
  })
})

describe('WarningsList', () => {
  it('lists each warning message', () => {
    render(
      <WarningsList
        warnings={[
          { code: 'weather_unavailable', message: 'Weather data is unavailable for every checkpoint.', route_id: null },
          { code: 'fewer_routes_than_requested', message: 'Only 2 of 3 requested routes were returned.', route_id: null },
        ]}
      />,
    )
    expect(screen.getByText(/unavailable for every checkpoint/)).toBeInTheDocument()
    expect(screen.getByText(/only 2 of 3/i)).toBeInTheDocument()
  })
})

describe('AnalysisError', () => {
  it('offers a retry for provider outages', async () => {
    const onRetry = vi.fn()
    const error = new ApiError({
      kind: 'provider',
      code: 'provider_unavailable',
      message: 'The weather provider is unavailable.',
      status: 503,
    })
    render(<AnalysisError error={error} onRetry={onRetry} />)
    expect(screen.getByRole('alert')).toHaveTextContent('The weather provider is unavailable.')
    await userEvent.click(screen.getByRole('button', { name: /retry/i }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('does not offer a retry for invalid input', () => {
    const error = new ApiError({ kind: 'validation', code: 'validation_error', message: 'Invalid.', status: 400 })
    render(<AnalysisError error={error} onRetry={() => undefined} />)
    expect(screen.queryByRole('button', { name: /retry/i })).not.toBeInTheDocument()
  })
})
