import type { Sector } from '../api/types'

/**
 * One glyph per sector on the 24-unit grid of the icon set. Sector identity on the map is carried
 * by the glyph (and the legend), never by colour alone: colour on the map means state.
 */
export const SECTOR_GLYPH: Record<Sector, string> = {
  power: 'M13 2L4 14h7l-1 8 9-12h-7l1-8z',
  water: 'M12 3c3.6 4.6 6 8 6 11a6 6 0 0 1-12 0c0-3 2.4-6.4 6-11z',
  telecom: 'M12 11v10M8.5 21h7M8.4 7.4a5 5 0 0 1 7.2 0M5.6 4.6a9 9 0 0 1 12.8 0M12 9.5v.5',
  health: 'M9.5 4h5v5.5H20v5h-5.5V20h-5v-5.5H4v-5h5.5z',
  transport:
    'M7 3h10a2 2 0 0 1 2 2v9a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V5a2 2 0 0 1 2-2zM5 10h14M8 21l2-4M16 21l-2-4',
  iccc_iot: 'M8 8h8v8H8zM10 4v4M14 4v4M10 16v4M14 16v4M4 10h4M4 14h4M16 10h4M16 14h4',
  it_support: 'M4 4h16v6H4zM4 14h16v6H4zM8 7h.5M8 17h.5',
  finance: 'M3 10l9-6 9 6M5 10v8M9.7 10v8M14.3 10v8M19 10v8M3 20h18',
}

export const GLOBE_GLYPH =
  'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18'
export const SHIELD_GLYPH = 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM8.5 12l2.5 2.5 4.5-5'
