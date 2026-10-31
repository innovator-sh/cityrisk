/**
 * Plain-language definitions of the terms the dashboard cannot avoid. Each one appears as a dotted
 * underline with the definition on hover or keyboard focus (components/Term.tsx), so nothing on a
 * screen is left unexplained (defects D-622). Keep each definition to what a first-time viewer
 * needs, with no other jargon in it.
 */
export type TermKey =
  'phe' | 'cityRisk' | 'likelyRange' | 'threatLevel' | 'evidence' | 'cvss' | 'fixWithin'

export const GLOSSARY: Record<TermKey, { short: string; text: string }> = {
  phe: {
    short: 'PHE',
    text: 'Person-hour equivalents: a measure of harm. How many people lose an essential service, and for how many hours. Hospital beds and life-safety systems count for more. Higher is worse.',
  },
  cityRisk: {
    short: 'City risk',
    text: 'The harm we expect over 24 hours, in PHE, averaged over thousands of simulated attacks on this synthetic city.',
  },
  likelyRange: {
    short: 'Likely range',
    text: 'The simulation was repeated with its uncertain inputs varied. In 8 of 10 repeats the city risk lands between these two values (the 10th and 90th percentiles).',
  },
  threatLevel: {
    short: 'Threat level',
    text: 'Baseline, Elevated or High. It rises when live attack data pushes city risk 10% (Elevated) or 30% (High) above what it is with no attack evidence.',
  },
  cvss: {
    short: 'CVSS',
    text: 'A public severity score from 0 to 10 for a known software flaw. It says how bad the flaw is in general, not how much damage it would do to this city.',
  },
  fixWithin: {
    short: 'Fix within',
    text: 'How soon the fix is needed. The assets whose security removes the most city risk are marked 24 h; the least, 30 d.',
  },
  evidence: {
    short: 'Evidence from this tick',
    text: 'How much this moment of recorded sensor data changes the odds that the asset is under attack. Above 1 makes an attack more likely; below 1, less likely.',
  },
}
