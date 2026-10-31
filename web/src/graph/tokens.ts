import { useMemo } from 'react'

/** Canvas libraries (Cytoscape, Leaflet paths) cannot read CSS variables, so resolve them once. */
export interface Tokens {
  ink: string
  ink2: string
  ink3: string
  line: string
  line2: string
  surface: string
  accent: string
  risk: string
  good: string
}

const read = (name: string, fallback: string): string => {
  const v = getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim()
  return v || fallback
}

export function useTokens(): Tokens {
  return useMemo(
    () => ({
      ink: read('ink', '#e9edf8'),
      ink2: read('ink2', '#aab4d0'),
      ink3: read('ink3', '#7f8aab'),
      line: read('line', '#1c2542'),
      line2: read('line2', '#2b3760'),
      surface: read('surface', '#10162a'),
      accent: read('accent', '#6f95ff'),
      risk: read('risk', '#ff7c4a'),
      good: read('good', '#52d9a3'),
    }),
    [],
  )
}
