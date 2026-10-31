import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Num as ApiNum } from '../api/types'
import { fmtPct, fmtPhe, fmtProb } from '../format'
import { Num } from './Num'

const n: ApiNum = { value: 17874513, badge: { kind: 'GRAPH', detail: 'engine; assumptions: seed' } }

describe('<Num>', () => {
  it('renders the formatted value and a sibling provenance mark', () => {
    const { container } = render(<Num n={n} format={fmtPhe} unit="PHE" />)
    const value = container.querySelector('[data-number]')
    const mark = container.querySelector('[data-badge]')
    expect(value).toHaveTextContent('17.9 M')
    expect(mark).toHaveAttribute('data-badge', 'GRAPH')
    expect(value?.parentElement).toBe(mark?.parentElement) // siblings, as the guide's e2e check expects
  })

  it('puts the API badge detail in the tooltip and the accessible name', () => {
    render(<Num n={n} format={fmtPhe} />)
    const mark = screen.getByRole('note')
    expect(mark.getAttribute('data-tip')).toContain('engine; assumptions: seed')
    expect(mark).toHaveAttribute('tabindex', '0')
  })

  it.each([
    ['FEED', 'Feed'],
    ['MODEL', 'Model'],
    ['ASSUMPTION', 'Assumption'],
    ['SYNTHETIC', 'Synthetic'],
  ] as const)('names the %s kind', (kind, word) => {
    render(<Num n={{ value: 1, badge: { kind, detail: 'd' } }} format={String} />)
    expect(screen.getByRole('note')).toHaveTextContent(word)
  })
})

describe('format helpers', () => {
  it('shapes PHE, percent and probability without changing the quantity', () => {
    expect(fmtPhe(104.44)).toBe('104')
    expect(fmtPhe(8569142)).toBe('8.6 M')
    expect(fmtPct(-20.42, 1)).toBe('−20.4%')
    expect(fmtPct(47.9, 1, true)).toBe('+47.9%')
    expect(fmtProb(0.704)).toBe('70%')
    expect(fmtProb(0.004)).toBe('<1%')
  })
})
