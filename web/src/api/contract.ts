/**
 * Runtime contract checks (defects.md D-604). Pure functions over parsed JSON, so the same checks
 * run on the mock fixtures today and on responses from the real API once Phase 4 lands.
 */
import type { BadgeKind } from './types'

const KINDS: ReadonlySet<string> = new Set<BadgeKind>([
  'FEED',
  'MODEL',
  'GRAPH',
  'ASSUMPTION',
  'SYNTHETIC',
])

/** Numeric fields that describe the run or identify a place, not the city (phase_4 P4-3, D-028). */
const EXEMPT_KEYS: ReadonlySet<string> = new Set([
  'lat',
  'lon',
  'rank',
  'asset_count',
  'seed',
  'startup_ms',
  'trials',
  'version',
  'schema_version',
])

type Json = null | boolean | number | string | Json[] | { [k: string]: Json }

export function isNum(v: unknown): boolean {
  if (typeof v !== 'object' || v === null) return false
  const o = v as { value?: unknown; badge?: { kind?: unknown; detail?: unknown } }
  return (
    typeof o.value === 'number' &&
    typeof o.badge === 'object' &&
    o.badge !== null &&
    typeof o.badge.kind === 'string' &&
    KINDS.has(o.badge.kind) &&
    typeof o.badge.detail === 'string' &&
    o.badge.detail.length > 0
  )
}

/** Paths of numeric leaves that are not wrapped in `{value, badge}` and not allow-listed. */
export function bareNumbers(value: Json, path = '$', key = '', parentKey = ''): string[] {
  if (isNum(value)) return []
  if (typeof value === 'number') {
    const ok = EXEMPT_KEYS.has(key) || key.endsWith('_at') || parentKey === 'sector_counts'
    return ok ? [] : [path]
  }
  if (Array.isArray(value))
    return value.flatMap((v, i) => bareNumbers(v, `${path}[${i}]`, key, parentKey))
  if (typeof value === 'object' && value !== null) {
    return Object.entries(value).flatMap(([k, v]) => bareNumbers(v, `${path}.${k}`, k, key))
  }
  return []
}

/** Every `badge` object in the tree has a known kind and a non-empty detail. */
export function badBadges(value: Json, path = '$'): string[] {
  if (Array.isArray(value)) return value.flatMap((v, i) => badBadges(v, `${path}[${i}]`))
  if (typeof value !== 'object' || value === null) return []
  const out: string[] = []
  for (const [k, v] of Object.entries(value)) {
    if (k === 'badge') {
      const b = v as { kind?: unknown; detail?: unknown }
      if (
        typeof b?.kind !== 'string' ||
        !KINDS.has(b.kind) ||
        typeof b.detail !== 'string' ||
        !b.detail
      ) {
        out.push(`${path}.badge`)
      }
    } else out.push(...badBadges(v, `${path}.${k}`))
  }
  return out
}

export function missingKeys(obj: unknown, keys: readonly string[]): string[] {
  if (typeof obj !== 'object' || obj === null) return [...keys]
  return keys.filter((k) => !(k in (obj as Record<string, unknown>)))
}

export const ASSET_SUMMARY_KEYS = [
  'asset_id',
  'name',
  'sector',
  'asset_type',
  'zone',
  'exposure_class',
  'lat',
  'lon',
  'rank',
  'P',
  'G',
  'R',
  'urgency',
  'confidence',
  'top_driver',
  'patchable',
  'weaknesses',
] as const
export const ASSET_DETAIL_KEYS = [
  ...ASSET_SUMMARY_KEYS,
  'vulns',
  'why',
  'paths',
  'controls',
] as const
export const CITY_KEYS = [
  'profile',
  'scenario',
  'asset_count',
  'sector_counts',
  'city_risk',
  'band',
  'threat_level',
  'top',
] as const
export const WHATIF_KEYS = [
  'before',
  'after',
  'delta',
  'delta_pct',
  'changed_assets',
  'refusals',
] as const
export const HEALTH_KEYS = [
  'status',
  'version',
  'profile',
  'scenario',
  'seed',
  'manifest_sha',
  'models_loaded',
  'startup_ms',
  'feeds',
] as const
export const PLAN_KEYS = [
  'budget_hours',
  'ours',
  'baseline',
  'ours_curve',
  'baseline_curve',
  'ot_refusals',
] as const
export const CASCADE_KEYS = ['asset_id', 'impact', 'steps', 'hours_lost'] as const
export const GRAPH_KEYS = ['kind', 'elements'] as const
