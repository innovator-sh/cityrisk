import { useMemo, useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import type cytoscape from 'cytoscape'
import { api } from '../api/client'
import { useAsset, useAssets, useGraph } from '../api/hooks'
import { useScenario } from '../api/scenario'
import { ACTION_LABEL, fmtAssets, fmtPct } from '../format'
import { Num } from '../components/Num'
import { useSelection } from '../state/selection'
import { CytoscapeCanvas } from './CytoscapeCanvas'
import { useSize } from './useSize'
import { LANES, layoutLanes } from './layout'
import { baseStyle } from './styles'
import { useTokens } from './tokens'

const HEIGHT = 440
/** Attack paths are drawn to the most valuable gateways: where securing one asset removes most risk. */
const FOCUS = 6
/** How many links of the top path are tried as the "best fix" (one /whatif call each). */
const LINK_FIX_MAX = 4

/**
 * Network graph in zone lanes (phase 6 P6-4 GraphPanel, kind = network). Every asset is a dot in
 * its zone lane, sized by its gateway-value decile; the most likely entry-to-target path to each
 * of the top gateways is drawn in ember, and the best single link fix is marked on the map.
 */
export function AttackPathView() {
  const { open } = useSelection()
  const tokens = useTokens()
  const graph = useGraph('network')
  const assets = useAssets({ sort: 'gateway_value' })
  const top = useMemo(() => (assets.data ?? []).slice(0, FOCUS), [assets.data])
  const sc = useScenario()
  const pathQs = useQueries({
    queries: top.map((a) => ({
      queryKey: ['paths', sc, a.asset_id, 1],
      queryFn: () => api.paths(a.asset_id, 1),
    })),
  })
  const best = useAsset(top[0]?.asset_id ?? null)
  // The links of the most likely path to the top gateway; a segment fix on one of them is the
  // "best fix" candidate. Each candidate is one /whatif call, so only a few are tried.
  const topHops = pathQs[0]?.data?.paths[0]?.hops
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
  const [hover, setHover] = useState<string | null>(null)

  const nodes = graph.data?.elements.nodes
  const edges = graph.data?.elements.edges
  const pathData = pathQs.map((q) => q.data)
  const ready = !!nodes && !!edges && w > 0 && pathData.every(Boolean)

  const built = useMemo(() => {
    if (!nodes || !edges || w === 0) return null
    const hotNodes = new Set<string>()
    const hotPairs = new Set<string>()
    for (const p of pathData) {
      const hops = p?.paths[0]?.hops ?? []
      hops.forEach((h, i) => {
        hotNodes.add(h.asset_id)
        if (i > 0) hotPairs.add(`${hops[i - 1].asset_id}->${h.asset_id}`)
      })
    }
    const labelled = new Set([...hotNodes, ...top.map((a) => a.asset_id)])
    const { pos, counts } = layoutLanes(
      nodes.map((n) => ({ id: n.data.id, zone: n.data.zone, sector: n.data.sector })),
      hotNodes,
    )
    const els: cytoscape.ElementDefinition[] = nodes.map((n) => ({
      data: {
        id: n.data.id,
        label: labelled.has(n.data.id) ? n.data.label : undefined,
        size: 5 + n.data.g_decile.value * 0.75 + (hotNodes.has(n.data.id) ? 3 : 0),
        hot: hotNodes.has(n.data.id),
      },
      position: { x: pos[n.data.id].x * w, y: pos[n.data.id].y * HEIGHT },
    }))
    for (const e of edges) {
      const d = e.data
      els.push({
        data: {
          id: d.id,
          source: d.source,
          target: d.target,
          hot: hotPairs.has(`${d.source}->${d.target}`),
        },
      })
    }
    return { els, pos, counts }
  }, [nodes, edges, w, pathData, top])

  // Best single link fix for the top gateway, offered under the map.
  const fixSource = edgeFix?.target.split('->')[0]
  const fixLabel = edgeFix
    ? edgeFix.target
        .split('->')
        .map((id) => nodes?.find((n) => n.data.id === id)?.data.label ?? id)
        .join(' → ')
    : ''

  const hoverName = nodes?.find((n) => n.data.id === hover)?.data.label

  return (
    <div>
      <div ref={ref} className="relative" style={{ height: HEIGHT }}>
        <div className="pointer-events-none absolute inset-0 grid grid-cols-4" aria-hidden>
          {LANES.map((lane, i) => (
            <div key={lane.key} className={i % 2 ? 'bg-surface2/60' : 'bg-surface2/20'}>
              <div className="flex items-baseline justify-between px-4 pt-3 text-[12.5px] text-ink3">
                <span>{lane.label}</span>
                <span>{built ? fmtAssets(built.counts[i]) : ''}</span>
              </div>
            </div>
          ))}
        </div>
        {ready && built ? (
          <div className="absolute inset-0">
            <CytoscapeCanvas
              elements={built.els}
              stylesheet={baseStyle(tokens)}
              height={HEIGHT}
              onNode={(id) => open(id)}
              onHover={setHover}
            />
          </div>
        ) : (
          <p className="absolute inset-0 grid place-items-center text-ink3">
            Loading the city graph…
          </p>
        )}
      </div>
      {edgeFix && fixSource ? (
        <div className="flex flex-wrap items-center gap-x-3 border-t border-line px-4 py-3 text-[13.5px]">
          <span className="text-ink3">Best fix for the top gateway</span>
          <button
            type="button"
            onClick={() => open(fixSource, 'fixes')}
            className="rounded-r1 text-left text-good hover:underline"
          >
            {ACTION_LABEL.segment} on {fixLabel}
          </button>
          <Num n={edgeFix.r.delta_pct} format={(v) => fmtPct(v, 1)} className="text-good" />
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-line px-4 py-3 text-[13px] text-ink3">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-2 w-2 rounded-full bg-ink3" />
          <span className="inline-block h-3 w-3 rounded-full bg-ink3" />
          <span className="inline-block h-4 w-4 rounded-full bg-ink3" />
          Larger means more city risk removed if secured
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-[3px] w-6 rounded bg-risk" />
          Most likely attack path
        </span>
        <span className="ml-auto text-ink2" aria-live="polite">
          {hoverName ?? 'Select a dot for details'}
        </span>
      </div>
    </div>
  )
}
