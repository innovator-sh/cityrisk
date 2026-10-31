import { useCallback, useEffect, useState } from 'react'

const KEY = 'cityrisk.sources'

/** "Sources" switch: shows the word label next to every provenance mark (persisted per browser). */
export function useSources(): [boolean, () => void] {
  const [on, setOn] = useState(() => {
    try {
      return localStorage.getItem(KEY) === '1'
    } catch {
      return false
    }
  })
  useEffect(() => {
    document.documentElement.dataset.sources = on ? 'on' : 'off'
    try {
      localStorage.setItem(KEY, on ? '1' : '0')
    } catch {
      /* private mode: keep the in-memory value */
    }
  }, [on])
  const toggle = useCallback(() => setOn((v) => !v), [])
  return [on, toggle]
}
