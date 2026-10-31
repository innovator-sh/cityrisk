import { useMemo, useState, type CSSProperties } from 'react'
import { useQueries } from '@tanstack/react-query'
import { api } from '../api/client'
import { useScenario } from '../api/scenario'
import { useAssets, useCascade, useGraph } from '../api/hooks'
import { DEP_LABEL, fmtAssets, fmtHours } from '../format'
import { Num } from '../components/Num'
import { useSelection } from '../state/selection'
import { buildImpactModel, type ServiceRow } from './impactModel'
import { useSize } from './useSize'

// Diagram geometry in pixels.
const HEAD_H = 52
const ROW_H = 58
const NOTE_H = 28

const DOWN_LABEL = 'Down'
const HOLD_LABEL = 'Holding'
/** Services drawn before "show all". */
const ROWS_SHOWN = 6
/** The slider opens at 3 h: by 6 h nearly every listed service is down, so the early hours show who holds. */
const DEFAULT_HOUR = 3

/**
 * Service impact: what stops if one asset is taken over, and when. Three columns answer it in
 * order: the asset that fails, the assets that depend on it directly (counted and named by kind),
 * and the services that stop, with what each depends on and how many hours its backup lasts. The
 * slider moves through the first 24 hours using the API's cascade. (Redesigned for clarity,
 * defects D-622.)
 */
export function ImpactView() {
  const { open } = useSelection()
  const sc = useScenario()
  const assets = useAssets({ sort: 'gateway_value' })
  const options = useMemo(() => (assets.data ?? []).slice(0, 10), [assets.data])
  // Default to the gateway whose takeover stops the most services: a gateway such as the VPN has
  // no dependents of its own, so its dependency cascade alone would be an empty picture.
  const sizes = useQueries({
    queries: options.map((o) => ({
      queryKey: ['cascade', sc, o.asset_id],
      queryFn: () => api.cascade(o.asset_id),
    })),
  })
  const affectedCounts = sizes.map((q) => q.data?.hours_lost.length ?? 0)
  const loaded = options.length > 0 && sizes.every((q) => q.data)
  const largest = loaded
    ? options[affectedCounts.indexOf(Math.max(...affectedCounts))].asset_id
    : null
  const [chosen, setChosen] = useState<string | null>(null)
  const focusId = chosen ?? largest ?? null
  const cascade = useCascade(focusId)
  const dep = useGraph('dependency')
  const [step, setStep] = useState<number | null>(null)
  const [showAll, setShowAll] = useState(false)
  const { ref, w } = useSize<HTMLDivElement>()

  const steps = cascade.data?.steps
  // The slider moves in the API's steps (a quarter hour each), not in hours: open at the step
  // whose time is DEFAULT_HOUR, read from the API's own times.
  const defaultStep = steps
    ? Math.max(
        0,
        steps.findIndex((s) => s.t.value >= DEFAULT_HOUR),
      )
    : 0
  const k = steps ? Math.min(step ?? defaultStep, steps.length - 1) : 0
  const down = useMemo(() => new Set(steps?.[k]?.down ?? []), [steps, k])

  const model = useMemo(() => {
    if (!steps || !dep.data || !focusId) return null
    const reach = new Set<string>([focusId])
    for (const s of steps) for (const id of s.down) reach.add(id)
    for (const h of cascade.data?.hours_lost ?? []) reach.add(h.asset_id)
    const rank = new Map((assets.data ?? []).map((a) => [a.asset_id, a.rank]))
    return buildImpactModel(focusId, reach, dep.data.elements.nodes, dep.data.elements.edges, rank)
  }, [steps, dep.data, focusId, assets.data, cascade.data])

  // Column geometry: two narrow card columns and a wide one for the services, with room for lines.
  const colW = Math.max(130, (w - 96) * 0.25)
  const x0 = 16
  const x1 = x0 + colW + 28
  const x2 = x1 + colW + 28
  const rowW = Math.max(240, w - x2 - 16)
  const drawn = showAll ? (model?.rows ?? []) : (model?.rows ?? []).slice(0, ROWS_SHOWN)
  const nRows = drawn.length
  const nGroups = model?.groups.length ?? 0
  const bodyH = Math.max(nRows, nGroups, 1) * ROW_H
  const moreRows = (model?.rows.length ?? 0) - drawn.length + (model?.hiddenRows ?? 0)
  const height = HEAD_H + bodyH + (moreRows > 0 || showAll ? NOTE_H : 0) + 12
  const centre = (count: number, i: number) =>
    HEAD_H + (bodyH - count * ROW_H) / 2 + i * ROW_H + ROW_H / 2
  const rowY = (i: number) => HEAD_H + i * ROW_H + ROW_H / 2
  // Where a line starts (right edge of its card) and ends (left edge of its card).
  const from = (key: string): { x: number; y: number } | null => {
    if (key === 'root') return { x: x0 + colW, y: HEAD_H + bodyH / 2 }
    const gi = model?.groups.findIndex((g) => g.key === key) ?? -1
    return gi >= 0 ? { x: x1 + colW, y: centre(nGroups, gi) } : null
  }
  const to = (key: string): { x: number; y: number } | null => {
    const gi = model?.groups.findIndex((g) => g.key === key) ?? -1
    if (gi >= 0) return { x: x1, y: centre(nGroups, gi) }
    const ri = drawn.findIndex((r) => r.id === key)
    return ri >= 0 ? { x: x2, y: rowY(ri) } : null
  }

  const focusName = options.find((o) => o.asset_id === focusId)?.name
  const downRows = drawn.filter((r) => down.has(r.id)).length
  const downAffected = model ? [...down].filter((id) => id !== model.root.id).length : 0

  return (
    <div>
      <p className="max-w-[78ch] px-4 pt-4 text-[14.5px] text-ink2">
        What stops if one asset is taken over. Services keep running on backup power or a second
        supply for a while, so move the slider to see who is still holding after each hour.
      </p>
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 text-[13.5px]">
        <label htmlFor="impact-focus" className="text-ink3">
          If this asset is taken over
        </label>
        <select
          id="impact-focus"
          className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-ink"
          value={focusId ?? ''}
          onChange={(e) => {
            setChosen(e.target.value)
            setShowAll(false)
            setStep(null)
          }}
        >
          {options.map((o, i) => (
            <option key={o.asset_id} value={o.asset_id}>
              {o.name}
              {sizes[i]?.data
                ? ` (${affectedCounts[i]} ${affectedCounts[i] === 1 ? 'asset' : 'assets'} affected)`
                : ''}
            </option>
          ))}
        </select>
      </div>

      <div ref={ref} className="relative" style={{ height }}>
        {model && w > 0 ? (
          model.affected === 0 ? (
            <p className="absolute inset-x-8 top-1/2 -translate-y-1/2 text-center text-ink2">
              Taking over this asset does not stop any other service by itself. Its risk comes from
              the assets it can reach, so see the attack path, or pick another asset above.
            </p>
          ) : (
            <>
              <svg
                className="pointer-events-none absolute inset-0"
                width={w}
                height={height}
                aria-hidden
              >
                {model.links.map((l) => {
                  const a = from(l.from)
                  const b = to(l.to)
                  if (!a || !b) return null
                  const isDown =
                    down.has(l.to) ||
                    model.groups.some((g) => g.key === l.to && g.ids.some((id) => down.has(id)))
                  const mid = (a.x + b.x) / 2
                  return (
                    <path
                      key={`${l.from}>${l.to}`}
                      d={`M${a.x},${a.y} C${mid},${a.y} ${mid},${b.y} ${b.x},${b.y}`}
                      fill="none"
                      stroke={isDown ? 'var(--risk)' : 'var(--line2)'}
                      strokeWidth={isDown ? 1.8 : 1.2}
                      opacity={isDown ? 0.9 : 0.8}
                    />
                  )
                })}
              </svg>

              {(
                [
                  ['The asset taken over', x0, ''],
                  [
                    'Depend on it directly',
                    x1,
                    nGroups ? fmtAssets(model.groups.reduce((s, g) => s + g.ids.length, 0)) : '',
                  ],
                  [
                    'Services that stop',
                    x2,
                    `${drawn.length} of ${model.rows.length + model.hiddenRows} shown by name`,
                  ],
                ] as [string, number, string][]
              ).map(([title, x, count]) => (
                <div
                  key={title}
                  className="absolute text-[13px]"
                  style={{ left: x, top: 12, width: title === 'Services that stop' ? rowW : colW }}
                >
                  <div className="font-medium text-ink">{title}</div>
                  <div className="text-ink3">{count}</div>
                </div>
              ))}

              <button
                type="button"
                onClick={() => open(model.root.id, 'cascade')}
                className="absolute rounded-r2 border border-risk bg-surface px-3 py-2 text-left hover:bg-hover"
                style={{ left: x0, top: HEAD_H + bodyH / 2 - 27, width: colW, height: 54 }}
              >
                <span className="block truncate text-[13.5px] font-medium text-ink">
                  {model.root.label}
                </span>
                <span className="text-[12.5px] text-risk">{DOWN_LABEL}</span>
              </button>

              {model.groups.map((g, i) => {
                const gDown = g.ids.filter((id) => down.has(id)).length
                return (
                  <div
                    key={g.key}
                    className={`absolute rounded-r2 border bg-surface px-3 py-2 ${gDown ? 'border-risk' : 'border-line2'}`}
                    style={{ left: x1, top: centre(nGroups, i) - 26, width: colW, height: 52 }}
                  >
                    <span className="block truncate text-[13.5px] font-medium text-ink">
                      {g.label}
                    </span>
                    <span className={`text-[12.5px] ${gDown ? 'text-risk' : 'text-ink3'}`}>
                      {gDown} of {g.ids.length} down
                    </span>
                  </div>
                )
              })}

              {drawn.map((r, i) => (
                <ServiceCard
                  key={r.id}
                  row={r}
                  isDown={down.has(r.id)}
                  style={{ left: x2, top: rowY(i) - 26, width: rowW, height: 52 }}
                  onOpen={() => open(r.id, 'cascade')}
                />
              ))}
              {moreRows > 0 || showAll ? (
                <div
                  className="absolute flex items-center gap-3 text-[12.5px] text-ink3"
                  style={{ left: x2, top: HEAD_H + bodyH + 2 }}
                >
                  {model.rows.length > ROWS_SHOWN ? (
                    <button
                      type="button"
                      onClick={() => setShowAll((v) => !v)}
                      className="rounded-r1 text-accent hover:underline"
                    >
                      {showAll ? 'Show fewer' : `Show all ${model.rows.length} named services`}
                    </button>
                  ) : null}
                  {model.hiddenRows ? (
                    <span>
                      and {model.hiddenRows} more {model.hiddenRows === 1 ? 'asset' : 'assets'}, not
                      listed
                    </span>
                  ) : null}
                </div>
              ) : null}
            </>
          )
        ) : (
          <p className="absolute inset-0 grid place-items-center text-ink3">Loading the cascade…</p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-4 py-3 text-[13.5px]">
        <label htmlFor="impact-hours" className="text-ink3">
          Hours after the attacker takes it over
        </label>
        <input
          id="impact-hours"
          type="range"
          min={0}
          max={Math.max(0, (steps?.length ?? 1) - 1)}
          value={k}
          onChange={(e) => setStep(Number(e.target.value))}
          className="w-64 accent-accent"
          disabled={!steps}
        />
        {steps ? <Num n={steps[k].t} format={fmtHours} /> : null}
        <span className="text-ink2" aria-live="polite">
          {model ? `${downAffected} of ${model.affected} dependent assets are down` : ''}
          {model && drawn.length ? ` (${downRows} of the ${drawn.length} listed below)` : ''}
        </span>
        <span className="ml-auto text-ink2">{focusName ?? ''}</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-line px-4 py-3 text-[13px] text-ink3">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 rounded-full bg-risk" />
          {DOWN_LABEL}: its supply failed and its backup has run out
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 rounded-full border border-ink3" />
          {HOLD_LABEL}: still on backup, or has another supply
        </span>
        <span>Backup time is how long a service holds after a supply fails.</span>
      </div>
    </div>
  )
}

function ServiceCard({
  row,
  isDown,
  style,
  onOpen,
}: {
  row: ServiceRow
  isDown: boolean
  style: CSSProperties
  onOpen: () => void
}) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className={`absolute flex items-center justify-between gap-3 rounded-r2 border bg-surface px-3 py-1.5 text-left hover:bg-hover ${isDown ? 'border-risk' : 'border-line2'}`}
      style={style}
    >
      <span className="min-w-0">
        <span className="block truncate text-[13.5px] font-medium text-ink">{row.label}</span>
        <span className="line-clamp-2 text-[12px] leading-snug text-ink3">
          {row.supplies.length === 0
            ? 'No supply recorded'
            : row.supplies.map((s, i) => (
                <span key={s.type}>
                  {i > 0 ? ' · ' : ''}
                  {DEP_LABEL[s.type] ?? s.type}{' '}
                  {s.backup.value === 0 ? (
                    'has no backup'
                  ) : (
                    <>
                      backup <Num n={s.backup} format={fmtHours} />
                    </>
                  )}
                  {s.failing < s.total ? ' (another supply)' : ''}
                </span>
              ))}
        </span>
      </span>
      <span
        className={`inline-flex shrink-0 items-center gap-1.5 text-[12.5px] ${isDown ? 'text-risk' : 'text-ink3'}`}
      >
        <span
          className={`inline-block h-2.5 w-2.5 rounded-full ${isDown ? 'bg-risk' : 'border border-ink3'}`}
          aria-hidden
        />
        {isDown ? DOWN_LABEL : HOLD_LABEL}
      </span>
    </button>
  )
}
