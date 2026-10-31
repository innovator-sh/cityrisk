import { useEffect, useState } from 'react'
import { adaptTimelinePoint } from './adapters'
import { API_BASE } from './client'
import type { components } from './types.gen'
import type { TimelinePoint } from './types'

export interface ReplayStream {
  points: TimelinePoint[]
  /** True from the first connection until the server sends `end` or the stream errors. */
  running: boolean
  error: string | null
}

/**
 * Subscribes to GET /api/replay/stream?replay_id=... (server-sent events, P5-5). Each message is
 * one TimelinePoint; an `end` event closes the stream. Pass null to stay idle.
 */
export function useReplayStream(replayId: string | null): ReplayStream {
  const [state, setState] = useState<ReplayStream>({ points: [], running: false, error: null })

  useEffect(() => {
    if (!replayId) {
      // Stopped from the panel: keep the points already drawn but leave the running state.
      setState((s) => (s.running ? { ...s, running: false } : s))
      return
    }
    setState({ points: [], running: true, error: null })
    const es = new EventSource(
      `${API_BASE}/replay/stream?replay_id=${encodeURIComponent(replayId)}`,
    )
    es.onmessage = (ev) => {
      const point = adaptTimelinePoint(
        JSON.parse(ev.data as string) as components['schemas']['TimelinePointOut'],
      )
      setState((s) => ({ ...s, points: [...s.points, point] }))
    }
    es.addEventListener('end', () => {
      setState((s) => ({ ...s, running: false }))
      es.close()
    })
    es.onerror = () => {
      setState((s) => ({
        ...s,
        running: false,
        error: s.points.length ? null : 'Replay stream failed',
      }))
      es.close()
    }
    return () => es.close()
  }, [replayId])

  return state
}
