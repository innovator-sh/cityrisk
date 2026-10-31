import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useReplayStream } from './sse'

class FakeEventSource {
  static last: FakeEventSource | null = null
  onmessage: ((ev: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  closed = false
  listeners = new Map<string, () => void>()
  constructor(public url: string) {
    FakeEventSource.last = this
  }
  addEventListener(name: string, fn: () => void) {
    this.listeners.set(name, fn)
  }
  close() {
    this.closed = true
  }
}

const point = {
  ts: 't0',
  asset_id: 'WTR-009',
  attack: false,
  source: 'synthetic',
  score: { value: 0.1, badge: { kind: 'SYNTHETIC', detail: 'x' } },
  lr: { value: 1, badge: { kind: 'SYNTHETIC', detail: 'x' } },
  p_before: { value: 0.01, badge: { kind: 'GRAPH', detail: 'x' } },
  p_after: { value: 0.01, badge: { kind: 'GRAPH', detail: 'x' } },
  city_risk: { value: 5, badge: { kind: 'GRAPH', detail: 'x' } },
  threat_level: 'baseline',
}

describe('useReplayStream', () => {
  beforeEach(() => vi.stubGlobal('EventSource', FakeEventSource))
  afterEach(() => vi.unstubAllGlobals())

  it('leaves the running state when the panel stops the replay, keeping the points', () => {
    const { result, rerender } = renderHook(({ id }) => useReplayStream(id), {
      initialProps: { id: 'r1' as string | null },
    })
    expect(result.current.running).toBe(true)
    act(() => FakeEventSource.last?.onmessage?.({ data: JSON.stringify(point) }))
    expect(result.current.points).toHaveLength(1)
    rerender({ id: null })
    expect(result.current.running).toBe(false)
    expect(result.current.points).toHaveLength(1)
    expect(FakeEventSource.last?.closed).toBe(true)
  })

  it('adapts each message and ends on the end event', () => {
    const { result } = renderHook(() => useReplayStream('r2'))
    act(() => FakeEventSource.last?.onmessage?.({ data: JSON.stringify(point) }))
    expect(result.current.points[0].p_before.badge.kind).toBe('GRAPH')
    act(() => FakeEventSource.last?.listeners.get('end')?.())
    expect(result.current.running).toBe(false)
  })
})
