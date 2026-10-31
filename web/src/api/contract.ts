/**
 * Runtime contract checks (defects.md D-604). Pure functions over parsed JSON, so the same checks
 * run on the mock fixtures and on responses from the real API. The shapes come from Phase 4's
 * `openapi.json`, not from a hand-kept list, so a change on the API side shows up here first.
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
  'count',
  'asset_count',
  'seed',
  'startup_ms',
  'trials',
  'version',
  'schema_version',
])

/** Objects whose values are counts keyed by name, not city numbers. */
const EXEMPT_PARENTS: ReadonlySet<string> = new Set(['sector_counts'])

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
    const ok =
      EXEMPT_KEYS.has(key) ||
      key.endsWith('_at') ||
      key.endsWith('_ms') ||
      EXEMPT_PARENTS.has(parentKey)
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

// ---- validation against the OpenAPI document -----------------------------------------------------

export interface Schema {
  $ref?: string
  type?: string
  required?: string[]
  properties?: Record<string, Schema>
  items?: Schema
  anyOf?: Schema[]
  additionalProperties?: Schema | boolean
  enum?: unknown[]
}

export interface OpenApiDoc {
  components: { schemas: Record<string, Schema> }
}

const typeOf = (v: unknown) =>
  v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v === 'object' ? 'object' : typeof v

/**
 * Problems found when checking `value` against the named response schema: a missing required
 * field, a wrong type, or a value outside an enum. Unknown extra fields are allowed (additive API
 * changes must not break the dashboard); `Number` objects are checked as `{value, badge}`.
 */
export function validateSchema(
  value: unknown,
  name: string,
  doc: OpenApiDoc,
  path = '$',
): string[] {
  const walk = (v: unknown, s: Schema, p: string): string[] => {
    if (s.$ref) {
      const target = s.$ref.split('/').pop() as string
      return validateSchema(v, target, doc, p)
    }
    if (s.anyOf) {
      const tries = s.anyOf.map((alt) => walk(v, alt, p))
      return tries.some((t) => t.length === 0) ? [] : (tries[0] ?? [`${p}: no variant matches`])
    }
    if (s.enum && !s.enum.includes(v))
      return [`${p}: ${String(v)} is not one of ${s.enum.join(', ')}`]
    const t = typeOf(v)
    const want = s.type
    if (want === 'integer' || want === 'number') {
      return t === 'number' && (want === 'number' || Number.isInteger(v))
        ? []
        : [`${p}: expected ${want}, got ${t}`]
    }
    if (want === 'null') return v === null ? [] : [`${p}: expected null`]
    if (want === 'array') {
      if (!Array.isArray(v)) return [`${p}: expected array, got ${t}`]
      const item = s.items
      return item ? v.flatMap((x, i) => walk(x, item, `${p}[${i}]`)) : []
    }
    if (want === 'object' || s.properties) {
      if (t !== 'object') return [`${p}: expected object, got ${t}`]
      const obj = v as Record<string, unknown>
      const out = (s.required ?? [])
        .filter((k) => !(k in obj))
        .map((k) => `${p}.${k}: required field is missing`)
      for (const [k, sub] of Object.entries(s.properties ?? {}))
        if (k in obj) out.push(...walk(obj[k], sub, `${p}.${k}`))
      const extra = s.additionalProperties
      if (extra && typeof extra === 'object' && !s.properties) {
        for (const [k, x] of Object.entries(obj)) out.push(...walk(x, extra, `${p}.${k}`))
      }
      return out
    }
    if (want === 'string') return t === 'string' ? [] : [`${p}: expected string, got ${t}`]
    if (want === 'boolean') return t === 'boolean' ? [] : [`${p}: expected boolean, got ${t}`]
    return []
  }
  const schema = doc.components.schemas[name]
  return schema ? walk(value, schema, path) : [`${path}: schema ${name} is not in the document`]
}

// ---- routes without a wire type yet (P5, P7): hand-kept key lists ----------------------------------

export const PLAN_KEYS = [
  'budget_hours',
  'ours',
  'baseline',
  'ours_curve',
  'baseline_curve',
  'ot_refusals',
] as const
