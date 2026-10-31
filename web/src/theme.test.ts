import { beforeEach, describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { getTheme, setTheme, toggleTheme } from './state/theme'

// Vitest hands CSS imports back empty, so read the stylesheet itself (a Windows checkout may
// have CRLF).
const css = readFileSync('src/index.css', 'utf-8') // vitest runs from web/
  .split('\r\n')
  .join('\n')

/** The variables of one theme block of index.css, as name -> #rrggbb. */
function block(selector: string): Record<string, string> {
  const start = css.indexOf(selector)
  expect(start, `${selector} block`).toBeGreaterThan(-1)
  const body = css.slice(css.indexOf('{', start) + 1, css.indexOf('}', start))
  const vars: Record<string, string> = {}
  for (const m of body.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) vars[m[1]] = m[2]
  return vars
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  const f = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const TEXT = ['ink', 'ink2', 'ink3', 'accent', 'risk', 'good', 'warn']
const SURFACES = ['bg', 'surface', 'surface2', 'hover']
const MARKS = ['p-feed', 'p-graph', 'p-model', 'p-assume', 'p-synth']

describe.each([
  ['dark', ":root,\n:root[data-theme='dark']"],
  ['light', ":root[data-theme='light']"],
])('%s theme colours', (_name, selector) => {
  const t = block(selector)

  it('defines every variable the other theme defines', () => {
    const other = block(
      selector.includes('light') ? ":root,\n:root[data-theme='dark']" : ":root[data-theme='light']",
    )
    expect(Object.keys(t).sort()).toEqual(Object.keys(other).sort())
  })

  it('keeps every text colour at 4.5:1 or better on every surface (WCAG AA)', () => {
    for (const fg of TEXT)
      for (const bg of SURFACES)
        expect(contrast(t[fg], t[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
  })

  it('keeps white text on the interactive fill at 4.5:1', () => {
    expect(contrast(t['accent-on'], t['accent-bg'])).toBeGreaterThanOrEqual(4.5)
  })

  it('keeps provenance marks visible (3:1) on cards', () => {
    for (const m of MARKS) expect(contrast(t[m], t.surface), m).toBeGreaterThanOrEqual(3)
  })
})

describe('theme store', () => {
  beforeEach(() => {
    localStorage.clear()
    setTheme('dark')
  })

  it('starts dark and switches both the document attribute and the saved choice', () => {
    expect(getTheme()).toBe('dark')
    toggleTheme()
    expect(getTheme()).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('cityrisk.theme')).toBe('light')
    toggleTheme()
    expect(document.documentElement.dataset.theme).toBe('dark')
  })
})
