import { describe, expect, it } from 'vitest'
import { ApiError, describeError, shouldRetry } from './client'

describe('error handling', () => {
  it('does not retry a 4xx, which would spend the per-minute request budget', () => {
    expect(shouldRetry(0, new ApiError(404, 'unknown route', null, null))).toBe(false)
    expect(shouldRetry(0, new ApiError(429, 'rate limited', null, 30))).toBe(false)
  })

  it('retries a server error once', () => {
    expect(shouldRetry(0, new ApiError(500, 'boom', 'abc', null))).toBe(true)
    expect(shouldRetry(1, new Error('network'))).toBe(true)
    expect(shouldRetry(2, new ApiError(500, 'boom', 'abc', null))).toBe(false)
  })

  it('tells the user how long to wait on a 429 and quotes the request ID otherwise', () => {
    expect(describeError(new ApiError(429, 'x', null, 30), 'The what-if failed')).toContain(
      'in 30 s',
    )
    expect(describeError(new ApiError(500, 'engine error', 'req-1', null), 'It failed')).toContain(
      'request req-1',
    )
    expect(describeError(new Error('offline'), 'It failed')).toContain('API is running')
  })
})
