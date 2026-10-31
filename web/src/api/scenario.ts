import { useSyncExternalStore } from 'react'

/**
 * The scenario the dashboard is looking at. Phase 4 serves every scenario but never switches a
 * server-side default: each read takes `?scenario=` and `/scenario/{name}` is a stateless read
 * (api/routers/scenario.py), so the choice lives in the browser (defects.md D-611).
 */
let active = 'baseline'
const listeners = new Set<() => void>()

export const getScenario = () => active

export function setScenario(name: string) {
  if (name === active) return
  active = name
  listeners.forEach((l) => l())
}

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export const useScenario = () => useSyncExternalStore(subscribe, getScenario)
