import { useSyncExternalStore } from 'react'

/**
 * Colour theme: dark by default, light when the user picks it (the choice is kept per browser).
 * It lives outside React state, like the scenario, because canvas libraries read the resolved
 * colours directly (src/graph/tokens.ts) and have to be told when they change.
 */
export type Theme = 'dark' | 'light'

const KEY = 'cityrisk.theme'

function stored(): Theme {
  try {
    return localStorage.getItem(KEY) === 'light' ? 'light' : 'dark'
  } catch {
    return 'dark'
  }
}

let current: Theme = typeof document === 'undefined' ? 'dark' : stored()
const listeners = new Set<() => void>()

function apply(theme: Theme) {
  document.documentElement.dataset.theme = theme
}

if (typeof document !== 'undefined') apply(current)

export const getTheme = (): Theme => current

export function setTheme(next: Theme) {
  if (next === current) return
  current = next
  apply(next) // before the listeners run, so tokens read the new colours
  try {
    localStorage.setItem(KEY, next)
  } catch {
    /* private mode: keep the in-memory value */
  }
  listeners.forEach((l) => l())
}

export const toggleTheme = () => setTheme(current === 'dark' ? 'light' : 'dark')

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export const useTheme = (): Theme => useSyncExternalStore(subscribe, getTheme)
