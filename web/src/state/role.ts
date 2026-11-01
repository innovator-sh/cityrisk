import { useSyncExternalStore } from 'react'

/** Who is using CityRisk. Kept per browser so the shortcuts and the top-bar chip follow the user. */
export type RoleId = 'iccc' | 'ciso' | 'ot' | 'cert' | 'cdac' | 'leader'

const KEY = 'cityrisk.role'
const ROLES: RoleId[] = ['iccc', 'ciso', 'ot', 'cert', 'cdac', 'leader']

function stored(): RoleId | null {
  try {
    const v = localStorage.getItem(KEY)
    return ROLES.includes(v as RoleId) ? (v as RoleId) : null
  } catch {
    return null
  }
}

let current: RoleId | null = typeof window === 'undefined' ? null : stored()
const listeners = new Set<() => void>()

export function setRole(next: RoleId | null) {
  current = next
  try {
    if (next) localStorage.setItem(KEY, next)
    else localStorage.removeItem(KEY)
  } catch {
    /* private mode: keep the in-memory value */
  }
  listeners.forEach((l) => l())
}

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export const useRole = (): RoleId | null => useSyncExternalStore(subscribe, () => current)
