import { describe, expect, it } from 'vitest'
import { GLOSSARY } from './glossary'

describe('glossary', () => {
  it('has a short name and a plain definition for every term', () => {
    for (const [key, entry] of Object.entries(GLOSSARY)) {
      expect(entry.short.length, key).toBeGreaterThan(1)
      expect(entry.text.length, key).toBeGreaterThan(40)
      expect(entry.text.length, key).toBeLessThan(320) // a tooltip, not a paragraph
    }
  })

  it('defines the threat level with the thresholds the API uses', () => {
    expect(GLOSSARY.threatLevel.text).toContain('10%')
    expect(GLOSSARY.threatLevel.text).toContain('30%')
  })
})
