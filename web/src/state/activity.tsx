import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import type { BadgeKind, Num } from '../api/types'

export type ActivityKind =
  'replay' | 'whatif' | 'flaw' | 'refused' | 'plan' | 'assumption' | 'scenario' | 'feeds'

export interface ActivityEvent {
  id: number
  /** Epoch milliseconds when the event was logged in this session. */
  ts: number
  kind: ActivityKind
  title: string
  detail?: string
  /** The API number the event is about (kept as an API `Num` so its provenance mark still shows). */
  effect?: Num
  /** How `effect` is formatted: `pct` for percent points, `phe` otherwise. */
  effectFormat?: 'pct' | 'phe'
  source: BadgeKind
  assetId?: string
  status: string
}

type NewEvent = Omit<ActivityEvent, 'id' | 'ts'>

interface Ctx {
  events: ActivityEvent[]
  log: (e: NewEvent) => void
}

const ActivityContext = createContext<Ctx | null>(null)

/**
 * Recent activity has no API route (phase 4/5/7 define none, defects.md D-608): it is a session log
 * of what the UI did (what-ifs, replays, scenario and assumption changes) plus signals the API
 * returned (feed verification, exploited-flaw matches). Newest first.
 */
export function ActivityProvider({ children }: { children: ReactNode }) {
  const [events, setEvents] = useState<ActivityEvent[]>([])
  const log = useCallback((e: NewEvent) => {
    setEvents((prev) => [{ ...e, id: prev.length + 1, ts: Date.now() }, ...prev])
  }, [])
  const value = useMemo(() => ({ events, log }), [events, log])
  return <ActivityContext.Provider value={value}>{children}</ActivityContext.Provider>
}

export function useActivity(): Ctx {
  const ctx = useContext(ActivityContext)
  if (!ctx) throw new Error('useActivity must be used inside <ActivityProvider>')
  return ctx
}

export const clock = (ts: number): string =>
  new Date(ts).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
