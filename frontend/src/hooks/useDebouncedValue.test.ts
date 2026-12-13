import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDebouncedValue } from './useDebouncedValue'

describe('useDebouncedValue', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('emits only the last value after the input settles', () => {
    const { result, rerender } = renderHook(({ value }) => useDebouncedValue(value, 80), {
      initialProps: { value: 0 },
    })
    for (const hour of [1, 2, 3, 4]) {
      rerender({ value: hour })
      act(() => vi.advanceTimersByTime(30))
    }
    expect(result.current).toBe(0)
    act(() => vi.advanceTimersByTime(80))
    expect(result.current).toBe(4)
  })
})
