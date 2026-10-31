import { useMemo, useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import { api } from '../api/client'
import { useAsset, useAssets, useGraph } from '../api/hooks'
import { useScenario } from '../api/scenario'
import { ACTION_LABEL, fmtAssets, fmtPct, fmtProb } from '../format'
import { Num } from '../components/Num'
import { useSelection } from '../state/selection'
import { useSize } from './useSize'
import { LANES } from './layout'
import { buildPathModel } from './pathModel'

/** Attack paths are drawn to the most valuable gateways: where securing one asset removes most risk. */
const FOCUS = 6
/** How many links of the top path are tried as the "best fix" (one /whatif call each). */
const LINK_FIX_MAX = 4

// Diagram geometry in pixels.
const HEAD_H = 84 // column headings
const ROW_H = 104 // one drawn asset, its name and the label of the step leading to it
const CHIP_H = 64 // the "other assets" group at the foot of a column
const DOT_PAD = 9 // half of the 18 px box a dot is centred in
const EDGE_GAP = 14 // lines stop this far from a dot so the arrowhead is visible

/**
 * Attack path: how an attacker could get from the internet to the assets that matter most.
 * Only the assets on the most likely routes are drawn and named, with each step labelled by how the
 * attacker makes it and how likely it is to succeed. Every other asset is counted in a group under
 * its column and listed on request, so there are no anonymous marks. (Redesigned for clarity,
 * defects D-622.)
 */
export function AttackPathView() {
  const { open } = useSelection()
  const graph = useGraph('network')
  const assets = useAssets({ sort: 'gateway_value' })
  const top = useMemo(() => (assets.data ?? []).slice(0, FOCUS), [assets.data])
  const sc = useScenario()
  const [chosen, setChosen] = useState<string | null>(null)
  // One query per top asset: the dropdown says how many steps each route has, and the first asset
  // with a real route (more than one asset) is shown by default. An entry point has no route.
  const routeQs = useQueries({
    queries: top.map((a) => ({
      queryKey: ['paths', sc, a.asset_id, 1],
      queryFn: () => api.paths(a.asset_id, 1),
    })),
  })
  const steps = (i: number) => Math.max(0, (routeQs[i]?.data?.paths[0]?.hops.length ?? 1) - 1)
  // Open on the longest route: a one-step route is the least informative picture.
  const longest = top.reduce((best, _, i) => (steps(i) > steps(best) ? i : best), 0)
  const targetId = chosen ?? top[longest]?.asset_id ?? null
  const targetName = top.find((a) => a.asset_id === targetId)?.name
  const route = { data: routeQs[top.findIndex((a) => a.asset_id === targetId)]?.data }
  const best = useAsset(top[0]?.asset_id ?? null)
  const topRoute = { data: routeQs[0]?.data }
  // The links of the most likely path to the top gateway; a segment fix on one of them is the
  // "best fix" candidate. Each candidate is one /whatif call, so only a few are tried.
  const topHops = topRoute.data?.paths[0]?.hops
  const topLinks = useMemo(
    () =>
      new Set(
        (topHops ?? []).slice(1).map((h, i) => `${(topHops ?? [])[i].asset_id}->${h.asset_id}`),
      ),
    [topHops],
  )
  const linkTargets = (best.data?.controls ?? [])
    .filter((c) => c.action_id === 'segment')
    .flatMap((c) => c.targets)
    .filter((t) => !t.refused && topLinks.has(t.target))
    .map((t) => t.target)
    .slice(0, LINK_FIX_MAX)
  const linkFixQs = useQueries({
    queries: linkTargets.map((target) => ({
      queryKey: ['linkfix', sc, target],
      queryFn: () => api.whatif({ actions: [{ id: 'segment', target }] }),
    })),
  })
  const edgeFix = linkFixQs
    .map((q, i) => ({ r: q.data, target: linkTargets[i] }))
    .filter((x): x is { r: NonNullable<typeof x.r>; target: string } => !!x.r)
    .sort((x, y) => x.r.delta_pct.value - y.r.delta_pct.value)[0]

  const { ref, w } = useSize<HTMLDivElement>()
  const [openLane, setOpenLane] = useState<number | null>(null)

  const nodes = graph.data?.elements.nodes
  const ready = !!nodes && !!route.data
  const model = useMemo(
    () => (nodes && route.data ? buildPathModel([route.data], nodes) : null),
    [nodes, route.data],
  )

  const laneW = w / LANES.length
  const height = HEAD_H + (model?.rows ?? 1) * ROW_H + CHIP_H + 8
  const at = (lane: number, row: number) => ({
    x: lane * laneW + laneW / 2,
    y: HEAD_H + row * ROW_H + 30,
  })
  const byId = new Map((model?.nodes ?? []).map((n) => [n.id, n]))

  const fixSource = edgeFix?.target.split('->')[0]
  const fixLabel = edgeFix
    ? edgeFix.target
        .split('->')
        .map((id) => nodes?.find((n) => n.data.id === id)?.data.label ?? id)
        .join(' → ')
    : ''

  return (
    <div>
      <p className="max-w-[78ch] px-4 pt-4 text-[14.5px] text-ink2">
        How an attacker could get from the internet to an asset that matters. Each orange line is a
        step the attacker takes, with how it is done and how likely it is to work.
      </p>
      <div className="flex flex-wrap items-center gap-3 px-4 pt-3 text-[13.5px]">
        <label htmlFor="route-target" className="text-ink3">
          Show the most likely route to
        </label>
        <select
          id="route-target"
          className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-ink"
          value={targetId ?? ''}
          onChange={(e) => {
            setChosen(e.target.value)
            setOpenLane(null)
          }}
        >
          {top.map((a, i) => (
            <option key={a.asset_id} value={a.asset_id}>
              {a.name}
              {routeQs[i]?.data
                ? steps(i) === 0
                  ? ' (an entry point)'
                  : ` (${steps(i)} ${steps(i) === 1 ? 'step' : 'steps'})`
                : ''}
            </option>
          ))}
        </select>
      </div>
      <div ref={ref} className="relative mt-2" style={{ height }}>
        <div className="pointer-events-none absolute inset-0 grid grid-cols-4" aria-hidden>
          {LANES.map((lane, i) => (
            <div key={lane.key} className={i % 2 ? 'bg-surface2/60' : 'bg-surface2/20'}>
              <div className="px-4 pt-3">
                <div className="flex items-baseline justify-between gap-2 text-[13px] font-medium text-ink">
                  <span>{lane.label}</span>
                  <span className="font-normal text-ink3">
                    {model ? fmtAssets(model.lanes[i].total) : ''}
                  </span>
                </div>
                <div className="text-[12.5px] text-ink3">{lane.hint}</div>
              </div>
            </div>
          ))}
        </div>

        {ready && model && model.edges.length === 0 ? (
          <p className="absolute inset-x-6 top-[96px] z-10 max-w-[60ch] rounded-r2 bg-surface/90 px-3 py-2 text-[13.5px] text-ink2">
            {targetName} can be reached directly from the internet, so there is no route to draw:
            the attacker starts here.
          </p>
        ) : null}
        {ready && model && w > 0 ? (
          <>
            <svg
              className="pointer-events-none absolute inset-0"
              width={w}
              height={height}
              aria-hidden
            >
              <defs>
                <marker
                  id="ap-arrow"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="7"
                  markerHeight="7"
                  orient="auto"
                >
                  <path d="M1 1 L9 5 L1 9 z" fill="var(--risk)" />
                </marker>
              </defs>
              {model.edges.map((e) => {
                const a = byId.get(e.from)
                const b = byId.get(e.to)
                if (!a || !b) return null
                const p = at(a.lane, a.row)
                const q = at(b.lane, b.row)
                const same = a.lane === b.lane
                const x1 = same ? p.x + EDGE_GAP : p.x + EDGE_GAP
                const x2 = same ? q.x + EDGE_GAP : q.x - EDGE_GAP
                const bend = same ? 56 : (x2 - x1) / 2
                const d = `M${x1},${p.y} C${x1 + bend},${p.y} ${x2 - (same ? -bend : bend)},${q.y} ${x2},${q.y}`
                return (
                  <path
                    key={`${e.from}->${e.to}`}
                    d={d}
                    fill="none"
                    stroke="var(--risk)"
                    strokeWidth={2.2}
                    strokeLinecap="round"
                    markerEnd="url(#ap-arrow)"
                  />
                )
              })}
            </svg>

            {model.edges.map((e) => {
              const a = byId.get(e.from)
              const b = byId.get(e.to)
              if (!a || !b) return null
              const p = at(a.lane, a.row)
              const q = at(b.lane, b.row)
              const same = a.lane === b.lane
              const mx = same ? p.x + 74 : (p.x + q.x) / 2
              // Above the line, so the name under each dot is never covered.
              const my = (p.y + q.y) / 2 - (same ? 0 : 30)
              return (
                <div
                  key={`l-${e.from}->${e.to}`}
                  className="pointer-events-none absolute w-[124px] -translate-x-1/2 -translate-y-1/2 rounded-r1 bg-surface/90 px-1.5 py-1 text-center text-[11.5px] leading-snug text-ink2"
                  style={{ left: mx, top: my }}
                >
                  <span className="font-medium text-ink" title={e.techniqueId ?? undefined}>
                    {e.technique}
                  </span>
                  <br />
                  <Num n={e.chance} format={fmtProb} /> chance
                </div>
              )
            })}

            {model.nodes.map((n) => {
              const p = at(n.lane, n.row)
              const size = 11 + n.decile.value * 1.3
              return (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => open(n.id)}
                  aria-label={`${n.label}, open details`}
                  className="absolute flex -translate-x-1/2 flex-col items-center rounded-r1 hover:bg-hover"
                  style={{ left: p.x, top: p.y - DOT_PAD, width: Math.max(80, laneW - 28) }}
                >
                  <span className="grid h-[18px] w-[18px] place-items-center">
                    <span
                      className="rounded-full bg-risk"
                      style={{ width: size, height: size }}
                      aria-hidden
                    />
                  </span>
                  <span className="mt-1 px-1 text-center text-[13px] font-medium leading-tight text-ink">
                    {n.label}
                  </span>
                </button>
              )
            })}

            {model.lanes.map((l) =>
              l.others.length ? (
                <div
                  key={l.lane}
                  className="absolute bottom-3"
                  style={{ left: l.lane * laneW + 12, width: laneW - 24 }}
                >
                  {openLane === l.lane ? (
                    <ul
                      className="absolute bottom-[calc(100%+6px)] left-0 right-0 max-h-56 overflow-y-auto rounded-r2 border border-line2 bg-surface2 py-1 text-[13px] shadow-xl"
                      aria-label={`Other assets: ${LANES[l.lane].label}`}
                    >
                      {l.others.map((o) => (
                        <li key={o.id}>
                          <button
                            type="button"
                            onClick={() => open(o.id)}
                            className="block w-full truncate px-3 py-1.5 text-left hover:bg-hover"
                          >
                            {o.label}
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => setOpenLane(openLane === l.lane ? null : l.lane)}
                    aria-expanded={openLane === l.lane}
                    className="w-full rounded-r2 border border-line2 bg-surface px-3 py-2 text-left text-[13px] text-ink2 hover:bg-hover"
                  >
                    <span className="font-medium text-ink">
                      {l.others.length} other {l.others.length === 1 ? 'asset' : 'assets'}
                    </span>
                    <span className="block text-ink3">
                      {openLane === l.lane ? 'Hide the list' : 'Show the list'}
                    </span>
                  </button>
                </div>
              ) : null,
            )}
          </>
        ) : (
          <p className="absolute inset-0 grid place-items-center text-ink3">
            Loading the attack paths…
          </p>
        )}
      </div>
      {edgeFix && fixSource ? (
        <div className="flex flex-wrap items-center gap-x-3 border-t border-line px-4 py-3 text-[13.5px]">
          <span className="text-ink3">Cheapest way to cut the route to the top asset</span>
          <button
            type="button"
            onClick={() => open(fixSource, 'fixes')}
            className="rounded-r1 text-left text-good hover:underline"
          >
            {ACTION_LABEL.segment} on {fixLabel}
          </button>
          <Num n={edgeFix.r.delta_pct} format={(v) => fmtPct(v, 1)} className="text-good" />
          <span className="text-ink3">city risk</span>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-line px-4 py-3 text-[13px] text-ink3">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-2 w-2 rounded-full bg-risk" />
          <span className="inline-block h-4 w-4 rounded-full bg-risk" />A bigger dot means more city
          risk goes away if that asset is secured
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-[3px] w-6 rounded bg-risk" />
          One step of the most likely route to {targetName}
        </span>
        <span className="text-ink3">Other assets are grouped under each column.</span>
      </div>
    </div>
  )
}
