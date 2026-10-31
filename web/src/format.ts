import type { TopDriver } from './api/types'
/**
 * The only place numbers are shaped for display. Nothing here derives a new quantity: it changes
 * units and rounding of values the API already returned (the UI never computes a number).
 */

/** PHE (person-hour equivalents) with a magnitude suffix: 17 874 513 -> "17.9 M", 104.4 -> "104". */
export function fmtPhe(v: number): string {
  const a = Math.abs(v)
  if (a >= 1e9) return `${(v / 1e9).toFixed(1)} B`
  if (a >= 1e6) return `${(v / 1e6).toFixed(1)} M`
  if (a >= 1e4) return `${(v / 1e3).toFixed(0)} k`
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)} k`
  if (a >= 100) return v.toFixed(0)
  return v.toFixed(1)
}

/** A value already in percent points (-20.42 -> "-20.4%"). `signed` forces a leading + or minus sign. */
export function fmtPct(v: number, digits = 1, signed = false): string {
  const body = Math.abs(v).toFixed(digits)
  const sign = v < 0 ? '−' : signed && v > 0 ? '+' : ''
  return `${sign}${body}%`
}

/** A probability in [0, 1] as a percentage: 0.704 -> "70%", 0.004 -> "<1%". */
export function fmtProb(p: number): string {
  if (p <= 0) return '0%'
  if (p < 0.01) return '<1%'
  return `${Math.round(p * 100)}%`
}

/** A small probability with two decimals under 1 %: 0.0031 -> "0.31%" (for values that move a little). */
export function fmtProbFine(p: number): string {
  const pct = p * 100
  if (pct <= 0) return '0%'
  if (pct < 1) return `${pct.toFixed(2)}%`
  if (pct < 10) return `${pct.toFixed(1)}%`
  return `${Math.round(pct)}%`
}

/** What a dependency link carries, in plain words. */
export const DEP_LABEL: Record<string, string> = {
  power: 'Power',
  water: 'Water',
  telecom: 'Telecom',
  control: 'Control signals',
  data: 'Data',
}

/** "1 asset", "2 assets". */
export const fmtAssets = (n: number): string => `${n} ${n === 1 ? 'asset' : 'assets'}`

export const fmtCvss = (v: number): string => v.toFixed(1)

export const fmtHours = (h: number): string =>
  Number.isInteger(h) ? `${h} h` : `${h.toFixed(1)} h`

const URGENCY: Record<string, string> = { '24h': '24 h', '7d': '7 d', '30d': '30 d' }
export const fmtUrgency = (u: string): string => URGENCY[u] ?? u

/** Plain-language names for engine identifiers shown to judges. */
export const SECTOR_LABEL: Record<string, string> = {
  power: 'Power',
  water: 'Water',
  telecom: 'Telecom',
  health: 'Health',
  transport: 'Transport',
  iccc_iot: 'Smart city and IoT',
  it_support: 'IT support',
  finance: 'Finance',
}

export const ZONE_LABEL: Record<string, string> = {
  internet: 'Internet',
  dmz: 'Perimeter',
  corp_it: 'IT network',
  ot_l3: 'Control systems',
  ot_l2: 'Control systems',
  ot_l1: 'Field devices',
}

export const WEAKNESS_LABEL: Record<string, string> = {
  default_creds: 'Default admin password',
  snmp_misconfig: 'Network management left open',
  remote_access_unrestricted: 'Open remote access',
  legacy_os: 'Old operating system',
  shared_vendor_creds: 'Shared vendor login',
  flat_it_ot: 'Flat IT and control network',
}

export const ACTION_LABEL: Record<string, string> = {
  patch_cve: 'Patch the flaw',
  enable_mfa: 'Require multi-factor sign-in',
  remove_default_creds: 'Remove the default password',
  remove_exposure: 'Remove internet exposure',
  segment: 'Segment the link',
  unidirectional_gateway: 'One-way gateway',
  disable_service: 'Turn off the open service',
  monitor: 'Monitor the link',
  backup_upgrade: 'Extend the backup',
}

const DRIVER_SOURCE: Record<string, string> = {
  KEV_FLOOR: 'on the CISA exploited list',
  EPSS: 'with an exploit score',
  MODEL: 'rated by the exploit model',
  WEAKNESS_FLOOR: 'a weakness sets the floor',
}

/** Plain-language "main driver" for an asset: the CVE or the weakness behind its local probability. */
export function fmtDriver(d: TopDriver | null): string {
  if (!d) return 'Reached only through other assets'
  const how = DRIVER_SOURCE[d.source] ?? d.source
  return d.kind === 'weakness'
    ? `Weakness: ${WEAKNESS_LABEL[d.id as keyof typeof WEAKNESS_LABEL] ?? d.id.replace(/_/g, ' ')}`
    : `${d.id}, ${how}`
}
