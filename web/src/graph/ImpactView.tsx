import { useMemo, useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import type cytoscape from 'cytoscape'
import { api } from '../api/client'
import { useScenario } from '../api/scenario'
import { useAssets, useCascade, useGraph } from '../api/hooks'
import { fmtAssets, fmtHours } from '../format'
import { Num } from '../components/Num'
import { useSelection } from '../state/selection'
import { CytoscapeCanvas } from './CytoscapeCanvas'
import { useSize } from './useSize'
import { layoutDepth } from './layout'
import { baseStyle } from './styles'
import { useTokens } from './tokens'

const HEIGHT = 440
const COLUMNS = ['Taken over', 'Depend on it', 'Next step', 'Further on']

/**
 * Service impact (P6-4 GraphPanel, kind = dependency): which assets lose service when one asset is
 * taken over, and when. Columns are dependency distance, the slider replays the 24 h cascade from
 * /api/cascade/{id}. The browser only draws what the API returns for each step.
 */
export function ImpactView() {
  const { open } = useSelection()
  const tokens = useTokens()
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
  const affected = sizes.map((q) => q.data?.hours_lost.length ?? 0)
  const loaded = options.length > 0 && sizes.every((q) => q.data)
  const largest = loaded ? options[affected.indexOf(Math.max(...affected))].asset_id : null
  const [chosen, setChosen] = useState<string | null>(null)
  const focusId = chosen ?? largest ?? null
  const cascade = useCascade(focusId)
  const dep = useGraph('dependency')
  const [step, setStep] = useState(24)
  const { ref, w } = useSize<HTMLDivElement>()
  const [hover, setHover] = useState<string | null>(null)

  const steps = cascade.data?.steps
  const k = steps ? Math.min(step, steps.length - 1) : 0
  const down = useMemo(() => new Set(steps?.[k]?.down ?? []), [steps, k])

  const built = useMemo(() => {
    if (!steps || !dep.data || !focusId || w === 0) return null
    const reach = new Set<string>([focusId])
    for (const s of steps) for (const id of s.down) reach.add(id)
    for (const h of cascade.data?.hours_lost ?? []) reach.add(h.asset_id)
    const nodes = dep.data.elements.nodes.filter((n) => reach.has(n.data.id))
    const edges = dep.data.elements.edges.filter(
      (e) => reach.has(e.data.source) && reach.has(e.data.target),
    )
    const ranked = new Map((assets.data ?? []).map((a) => [a.asset_id, a.rank]))
    const sector = new Map(nodes.map((n) => [n.data.id, n.data.sector]))
    // Hospitals first, then the assets that matter most to the city; the rest are counted, not drawn.
    const priority = (id: string) =>
      id === focusId ? -2 : sector.get(id) === 'health' ? -1 : (ranked.get(id) ?? 999)
    const { pos, total } = layoutDepth(
      focusId,
      edges.map((e) => ({ source: e.data.source, target: e.data.target })),
      nodes.map((n) => ({ id: n.data.id, zone: n.data.zone, sector: n.data.sector })),
      reach,
      COLUMNS.length - 1,
      priority,
    )
    const shown = nodes.filter((n) => n.data.id in pos)
    const shownEdges = edges.filter((e) => e.data.source in pos && e.data.target in pos)
    const hidden = COLUMNS.map((_, c) => {
      const drawn = shown.filter((n) => pos[n.data.id].x === (c + 0.5) / COLUMNS.length).length
      return total[c] - drawn
    })
    return { reach, nodes: shown, edges: shownEdges, pos, counts: total, hidden, ranked }
  }, [steps, dep.data, focusId, w, assets.data, cascade.data])

  const els: cytoscape.ElementDefinition[] = useMemo(() => {
    if (!built) return []
    const out: cytoscape.ElementDefinition[] = built.nodes.map((n) => {
      const isDown = down.has(n.data.id)
      const important =
        n.data.id === focusId ||
        n.data.sector === 'health' ||
        (built.ranked.get(n.data.id) ?? 99) <= 5
      return {
        data: {
          id: n.data.id,
          label: important ? n.data.label : undefined,
          size: n.data.sector === 'health' ? 16 : 7 + n.data.g_decile.value * 0.9,
          down: isDown,
          service: n.data.sector === 'health',
          hot: n.data.id === focusId,
        },
        position: { x: built.pos[n.data.id].x * w, y: built.pos[n.data.id].y * HEIGHT },
      }
    })
    for (const e of built.edges) {
      out.push({
        data: {
          id: e.data.id,
          source: e.data.source,
          target: e.data.target,
          soft: down.has(e.data.target) && down.has(e.data.source),
        },
      })
    }
    return out
  }, [built, down, focusId, w])

  const focusName = options.find((o) => o.asset_id === focusId)?.name
  const hoverName = built?.nodes.find((n) => n.data.id === hover)?.data.label

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 text-[13.5px]">
        <label htmlFor="impact-focus" className="text-ink3">
          If this asset is taken over
        </label>
        <select
          id="impact-focus"
          className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-ink"
          value={focusId ?? ''}
          onChange={(e) => setChosen(e.target.value)}
        >
          {options.map((o, i) => (
            <option key={o.asset_id} value={o.asset_id}>
              {o.name}
              {sizes[i]?.data ? ` (${affected[i]} assets affected)` : ''}
            </option>
          ))}
        </select>
      </div>
      <div ref={ref} className="relative" style={{ height: HEIGHT }}>
        <div className="pointer-events-none absolute inset-0 grid grid-cols-4" aria-hidden>
          {COLUMNS.map((c, i) => (
            <div key={c} className={i % 2 ? 'bg-surface2/60' : 'bg-surface2/20'}>
              <div className="flex items-baseline justify-between px-4 pt-3 text-[12.5px] text-ink3">
                <span>{c}</span>
                <span>
                  {built
                    ? `${fmtAssets(built.counts[i])}${built.hidden[i] ? `, ${built.counts[i] - built.hidden[i]} drawn` : ''}`
                    : ''}
                </span>
              </div>
            </div>
          ))}
        </div>
        {built ? (
          <div className="absolute inset-0">
            <CytoscapeCanvas
              elements={els}
              stylesheet={baseStyle(tokens)}
              height={HEIGHT}
              onNode={(id) => open(id, 'cascade')}
              onHover={setHover}
            />
          </div>
        ) : (
          <p className="absolute inset-0 grid place-items-center text-ink3">Loading the cascade…</p>
        )}
        {built && built.reach.size <= 1 ? (
          <p className="absolute inset-x-8 top-1/2 -translate-y-1/2 text-center text-ink2">
            Taking over this asset does not stop any other service by itself. Its risk comes from
            the assets it can reach, so see the attack path, or pick another asset above.
          </p>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-4 py-3 text-[13.5px]">
        <label htmlFor="impact-hours" className="text-ink3">
          Hours after the compromise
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
          {built ? `${down.size} of ${built.reach.size} affected assets are down` : ''}
        </span>
        <span className="ml-auto text-ink2">{hoverName ?? focusName ?? ''}</span>
      </div>
    </div>
  )
}
