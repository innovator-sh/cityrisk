import { describe, expect, it } from 'vitest'
import assumptions from '../mock/fixtures/assumptions.json'
import { assumptionLabel, hasAssumptionLabel } from './assumptionLabels'

const rows = assumptions.rows as { key: string; editable: boolean }[]

describe('assumption labels', () => {
  it('has a plain label for every setting the API serves, so no raw key is the only text', () => {
    const missing = rows.filter((r) => !hasAssumptionLabel(r.key)).map((r) => r.key)
    expect(missing).toEqual([])
  })

  it('never shows developer references in a label', () => {
    for (const r of rows) {
      const label = assumptionLabel(r.key)
      expect(label, r.key).not.toMatch(/§|D-\d{3}|P\d\b|[a-z]+_[a-z]+/)
    }
  })

  it('falls back to the key in words for a setting added later', () => {
    expect(assumptionLabel('new_thing.value')).toBe('New thing value')
  })
})
