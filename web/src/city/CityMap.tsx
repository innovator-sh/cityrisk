import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { Sector } from '../api/types'
import { BASE, DISTRICTS, H, INTERNET, W, WATERS } from './geo'
import { GLOBE_GLYPH, SECTOR_GLYPH, SHIELD_GLYPH } from './glyphs'

export interface MapAsset {
  id: string
  name: string
  sector: Sector
  x: number
  y: number
  /** Gateway-value decile 0-10 (from the API's G_decile); sizes the risk halo only. */
  g: number
}

export type AssetState = 'compromised' | 'down' | 'protected' | 'evidence'
export type Layer = 'risk' | 'supply' | 'network'

export interface MapLink {
  source: string
  target: string
  /** Network links: true for flat (unsegmented) links an attacker crosses freely. */
  weak?: boolean
}

interface Props {
  assets: MapAsset[]
  supply: MapLink[]
  network: MapLink[]
  layer: Layer
  states?: Map<string, AssetState>
  /** Attack path, entry first; `revealed` counts drawn segments (internet -> first hop is one). */
  path?: { hops: string[]; revealed: number; blockedAt?: number | null } | null
  /** Assets that have lost service: their outgoing supply lines animate. */
  failing?: Set<string>
  /** Assets taking part in the current story; the rest of the city dims. */
  involved?: Set<string> | null
  selected?: string | null
  labels: string[]
  focus?: string[] | null
  onSelect: (id: string | null) => void
  renderTip?: (id: string) => ReactNode
  /** Pixels on the left kept clear for overlay panels. */
  insetLeft?: number
  children?: ReactNode
}

interface Box {
  x: number
  y: number
  w: number
  h: number
}
/** Whole-city view: extra sea on the west keeps the legend off the land. */
/** The coast with a strip of sea (and the internet origin offshore): what "whole city" frames. */
const LAND_BOX = { x0: 52, x1: 915, y0: -6, y1: H + 6 }
const MIN_W = W / 4

/**
 * The whole-city view for a container of this size: the land box fills the space right of
 * `inset` pixels (where overlay panels sit), centred across and anchored to the top (spare height
 * falls to the harbour in the south), and the view box takes the container's
 * aspect so nothing is letterboxed.
 */
function fitBox(size: { w: number; h: number } | null, inset: number): Box {
  const lw = LAND_BOX.x1 - LAND_BOX.x0
  const lh = LAND_BOX.y1 - LAND_BOX.y0
  if (!size || size.w < 80 || size.h < 80) return { x: LAND_BOX.x0, y: LAND_BOX.y0, w: lw, h: lh }
  const pad = 14
  const availW = Math.max(80, size.w - inset - 2 * pad)
  const availH = Math.max(80, size.h - 2 * pad)
  const s = Math.min(availW / lw, availH / lh)
  const extraX = (availW - lw * s) / 2
  return {
    x: LAND_BOX.x0 - (inset + pad + extraX) / s,
    y: LAND_BOX.y0 - pad / s, // anchored north: the city runs on past the top edge
    w: size.w / s,
    h: size.h / s,
  }
}

/** Bend a segment slightly so attack hops read as arcs, not as the straight network links. */
function arc(a: [number, number], b: [number, number], bend = 0.16) {
  const mx = (a[0] + b[0]) / 2
  const my = (a[1] + b[1]) / 2
  const dx = b[0] - a[0]
  const dy = b[1] - a[1]
  const c: [number, number] = [mx - dy * bend, my + dx * bend]
  return { d: `M${a[0]},${a[1]}Q${c[0]},${c[1]} ${b[0]},${b[1]}`, a, b, c }
}

const quadAt = (s: ReturnType<typeof arc>, t: number): [number, number] => {
  const u = 1 - t
  return [
    u * u * s.a[0] + 2 * u * t * s.c[0] + t * t * s.b[0],
    u * u * s.a[1] + 2 * u * t * s.c[1] + t * t * s.b[1],
  ]
}

/** The "packet" that travels along the newest hop of an attack. */
function Packet({ seg, k }: { seg: ReturnType<typeof arc>; k: number }) {
  const [t, setT] = useState(0)
  useEffect(() => {
    let raf = 0
    const start = performance.now()
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / 900)
      setT(1 - (1 - p) ** 3)
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [seg])
  if (t >= 1) return null
  const [x, y] = quadAt(seg, t)
  return (
    <g pointerEvents="none">
      <circle cx={x} cy={y} r={9 * k} fill="var(--crit)" opacity={0.25} />
      <circle cx={x} cy={y} r={4 * k} fill="var(--crit)" />
    </g>
  )
}

/** Greedy label placement: right, left, above, below; the first spot that hits no earlier label. */
function placeLabels(ids: string[], byId: Map<string, MapAsset>, k: number) {
  const size = 18 * k
  const placed: {
    id: string
    x: number
    y: number
    anchor: 'start' | 'end' | 'middle'
    box: Box
  }[] = []
  const hit = (b: Box) =>
    placed.some(
      (p) =>
        b.x < p.box.x + p.box.w &&
        b.x + b.w > p.box.x &&
        b.y < p.box.y + p.box.h &&
        b.y + b.h > p.box.y,
    )
  for (const id of ids) {
    const a = byId.get(id)
    if (!a) continue
    const w = a.name.length * size * 0.56
    const h = size * 1.2
    const off = 19 * k
    const options = [
      {
        x: a.x + off,
        y: a.y + size * 0.35,
        anchor: 'start' as const,
        box: { x: a.x + off, y: a.y - h / 2, w, h },
      },
      {
        x: a.x - off,
        y: a.y + size * 0.35,
        anchor: 'end' as const,
        box: { x: a.x - off - w, y: a.y - h / 2, w, h },
      },
      {
        x: a.x,
        y: a.y - off - 2 * k,
        anchor: 'middle' as const,
        box: { x: a.x - w / 2, y: a.y - off - h, w, h },
      },
      {
        x: a.x,
        y: a.y + off + size,
        anchor: 'middle' as const,
        box: { x: a.x - w / 2, y: a.y + off, w, h },
      },
    ]
    const pick = options.find((o) => !hit(o.box)) ?? options[0]
    placed.push({ id, ...pick })
  }
  return placed
}

/**
 * The city as a map: 90 assets on a stylised, Mumbai-like base map, with the risk halo, supply and
 * network layers, and the simulation states drawn on top. SVG, so it scales crisply and needs no
 * tiles. Wheel or the buttons zoom, drag pans; markers and labels keep their size on screen.
 */
export function CityMap({
  assets,
  supply,
  network,
  layer,
  states,
  path,
  failing,
  involved,
  selected,
  labels,
  focus,
  onSelect,
  renderTip,
  insetLeft = 0,
  children,
}: Props) {
  const svgRef = useRef<SVGSVGElement>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState<{ w: number; h: number } | null>(null)
  const full = useMemo(() => fitBox(size, insetLeft), [size, insetLeft])
  const fullRef = useRef(full)
  fullRef.current = full
  const [vb, setVb] = useState<Box>(full)
  useEffect(() => {
    const el = wrapRef.current
    if (!el) return
    const read = () => {
      const r = el.getBoundingClientRect()
      setSize((s) =>
        s && Math.abs(s.w - r.width) < 1 && Math.abs(s.h - r.height) < 1
          ? s
          : { w: r.width, h: r.height },
      )
    }
    read()
    const ro = new ResizeObserver(read)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const [hover, setHover] = useState<{ id: string; x: number; y: number } | null>(null)
  const anim = useRef(0)
  const vbRef = useRef(vb)
  vbRef.current = vb
  const drag = useRef<{ x: number; y: number; vb: Box; moved: boolean } | null>(null)
  const byId = useMemo(() => new Map(assets.map((a) => [a.id, a])), [assets])
  const k = vb.w / full.w // markers and text keep their on-screen size while zooming

  const clamp = useCallback((b: Box): Box => {
    const F = fullRef.current
    const w = Math.min(F.w, Math.max(MIN_W, b.w))
    const h = w * (F.h / F.w)
    return {
      w,
      h,
      x: Math.min(F.x + F.w - w, Math.max(F.x, b.x)),
      y: Math.min(F.y + F.h - h, Math.max(F.y, b.y)),
    }
  }, [])

  const animateTo = useCallback((target: Box) => {
    cancelAnimationFrame(anim.current)
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (reduce) {
      setVb(target)
      return
    }
    const from = { ...vbRef.current }
    const start = performance.now()
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / 800)
      const e = 1 - (1 - p) ** 3
      setVb({
        x: from.x + (target.x - from.x) * e,
        y: from.y + (target.y - from.y) * e,
        w: from.w + (target.w - from.w) * e,
        h: from.h + (target.h - from.h) * e,
      })
      if (p < 1) anim.current = requestAnimationFrame(step)
    }
    anim.current = requestAnimationFrame(step)
  }, [])
  // Frame the assets of the current story (or the whole city when there is none).
  const focusKey = focus?.join('|') ?? ''
  useEffect(() => {
    const pts = (focus ?? []).map((id) => byId.get(id)).filter((a): a is MapAsset => !!a)
    if (pts.length === 0) {
      cancelAnimationFrame(anim.current) // a frame set before the size was known
      if (size) setVb(full)
      else animateTo(full)
      return
    }
    const xs = pts.map((p) => p.x).concat(path?.hops.length ? [INTERNET[0]] : [])
    const ys = pts.map((p) => p.y).concat(path?.hops.length ? [INTERNET[1]] : [])
    const x0 = Math.min(...xs) - 90
    const x1 = Math.max(...xs) + 260 // labels run to the right of their markers
    const y0 = Math.min(...ys) - 110
    const y1 = Math.max(...ys) + 110
    const aspect = full.h / full.w
    const w = Math.max(x1 - x0, (y1 - y0) / aspect, MIN_W * 1.6)
    const h = w * aspect
    animateTo(clamp({ x: (x0 + x1) / 2 - w / 2, y: (y0 + y1) / 2 - h / 2, w, h }))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-frame only when the story changes
  }, [focusKey, byId, full])

  useEffect(() => {
    const el = svgRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      cancelAnimationFrame(anim.current)
      const r = el.getBoundingClientRect()
      const cur = vbRef.current
      const scale = Math.max(cur.w / r.width, cur.h / r.height)
      const px = cur.x + (e.clientX - r.left) * scale - (r.width * scale - cur.w) / 2
      const py = cur.y + (e.clientY - r.top) * scale - (r.height * scale - cur.h) / 2
      const f = Math.exp(e.deltaY * 0.0015)
      const F = fullRef.current
      const w = Math.min(F.w, Math.max(MIN_W, cur.w * f))
      const ratio = w / cur.w
      setVb(
        clamp({
          x: px - (px - cur.x) * ratio,
          y: py - (py - cur.y) * ratio,
          w,
          h: w * (F.h / F.w),
        }),
      )
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [clamp])

  const zoomBy = (f: number) => {
    const w = Math.min(full.w, Math.max(MIN_W, vb.w * f))
    const h = w * (full.h / full.w)
    animateTo(clamp({ x: vb.x + (vb.w - w) / 2, y: vb.y + (vb.h - h) / 2, w, h }))
  }

  const segments = useMemo(() => {
    if (!path) return []
    const pts = path.hops.map((id) => byId.get(id)).filter((a): a is MapAsset => !!a)
    const out = []
    let prev: [number, number] = INTERNET
    for (const p of pts) {
      out.push(arc(prev, [p.x, p.y], out.length === 0 ? 0.22 : 0.16))
      prev = [p.x, p.y]
    }
    return out
  }, [path, byId])

  const placedLabels = useMemo(() => placeLabels(labels, byId, k), [labels, byId, k])
  const dimmed = (id: string) => (involved ? !involved.has(id) : false)
  const tipAsset = hover ? byId.get(hover.id) : undefined

  return (
    <div
      ref={wrapRef}
      className="relative h-full w-full overflow-hidden bg-sea"
      data-testid="city-map"
    >
      <svg
        ref={svgRef}
        viewBox={`${vb.x} ${vb.y} ${vb.w} ${vb.h}`}
        preserveAspectRatio="xMidYMid meet"
        className="absolute inset-0 h-full w-full touch-none select-none"
        role="img"
        aria-label="Map of the synthetic city with its 90 critical assets"
        onPointerDown={(e) => {
          drag.current = { x: e.clientX, y: e.clientY, vb, moved: false }
        }}
        onPointerMove={(e) => {
          const d = drag.current
          if (!d) return
          const dx = e.clientX - d.x
          const dy = e.clientY - d.y
          if (!d.moved && Math.hypot(dx, dy) < 4) return
          d.moved = true
          const r = svgRef.current?.getBoundingClientRect()
          if (!r) return
          const scale = Math.max(d.vb.w / r.width, d.vb.h / r.height)
          cancelAnimationFrame(anim.current)
          setVb(clamp({ ...d.vb, x: d.vb.x - dx * scale, y: d.vb.y - dy * scale }))
        }}
        onPointerUp={(e) => {
          const d = drag.current
          drag.current = null
          if (d && !d.moved && e.target === svgRef.current) onSelect(null)
        }}
        onPointerLeave={() => {
          drag.current = null
          setHover(null)
        }}
      >
        <defs>
          <radialGradient id="city-halo">
            <stop offset="0%" stopColor="var(--risk)" stopOpacity={0.75} />
            <stop offset="45%" stopColor="var(--risk)" stopOpacity={0.32} />
            <stop offset="100%" stopColor="var(--risk)" stopOpacity={0} />
          </radialGradient>
        </defs>
        {/* ---- base map ---- */}
        <rect x={-W} y={-H} width={3 * W} height={3 * H} fill="var(--sea)" />
        <path d={BASE.mainland} fill="var(--land)" opacity={0.6} />
        <path d={BASE.land} fill="none" stroke="var(--coast)" strokeWidth={10 * k} opacity={0.25} />
        <path d={BASE.land} fill="var(--land)" stroke="var(--coast)" strokeWidth={1.2 * k} />
        <path d={BASE.island} fill="var(--land)" stroke="var(--coast)" strokeWidth={1 * k} />
        <path d={BASE.blocks} fill="var(--block)" />
        <path d={BASE.parks} fill="var(--park)" />
        <path d={BASE.lakes} fill="var(--lake)" stroke="var(--coast)" strokeWidth={1 * k} />
        {BASE.roads.map((d, i) => (
          <path
            key={`r${i}`}
            d={d}
            fill="none"
            stroke="var(--road)"
            strokeWidth={4 * k}
            strokeLinecap="round"
          />
        ))}
        {BASE.rail.map((d, i) => (
          <g key={`t${i}`}>
            <path d={d} fill="none" stroke="var(--rail)" strokeWidth={1.6 * k} />
            <path
              d={d}
              fill="none"
              stroke="var(--rail)"
              strokeWidth={5 * k}
              strokeDasharray={`${1.2 * k} ${7 * k}`}
            />
          </g>
        ))}
        {DISTRICTS.map((l) => (
          <text
            key={l.text}
            x={l.x}
            y={l.y}
            textAnchor="middle"
            fontSize={13 * k}
            letterSpacing={2.6 * k}
            fill="var(--ink3)"
            opacity={0.85}
            style={{ textTransform: 'uppercase', fontWeight: 600 }}
          >
            {l.text}
          </text>
        ))}
        {WATERS.map((l) => (
          <text
            key={l.text}
            x={l.x}
            y={l.y}
            textAnchor="middle"
            fontSize={15 * k}
            fill="var(--ink3)"
            opacity={0.85}
            fontStyle="italic"
            transform={
              l.text === 'Creek'
                ? `rotate(-80 ${l.x} ${l.y})`
                : l.text === 'Arabian Sea'
                  ? `rotate(-90 ${l.x} ${l.y})`
                  : undefined
            }
          >
            {l.text}
          </text>
        ))}

        {/* ---- risk halos: one hue, size and strength follow the gateway-value decile ---- */}
        {layer === 'risk'
          ? assets
              .filter((a) => a.g > 0)
              .map((a) => (
                <circle
                  key={`h${a.id}`}
                  cx={a.x}
                  cy={a.y}
                  r={(14 + a.g * 3.4) * k}
                  fill="url(#city-halo)"
                  opacity={(0.25 + a.g * 0.075) * (dimmed(a.id) ? 0.3 : 1)}
                  pointerEvents="none"
                />
              ))
          : null}

        {/* ---- supply lines (dependencies) ---- */}
        {(layer === 'supply' || (failing && failing.size > 0)) &&
          supply.map((l, i) => {
            const s = byId.get(l.source)
            const t = byId.get(l.target)
            if (!s || !t) return null
            const cut = (failing?.has(l.source) && failing.has(l.target)) ?? false
            if (layer !== 'supply' && !cut) return null
            const seg = arc([s.x, s.y], [t.x, t.y], 0.12)
            return (
              <path
                key={`s${i}`}
                d={seg.d}
                fill="none"
                stroke={cut ? 'var(--warn)' : 'var(--ink3)'}
                strokeWidth={(cut ? 1.3 : 1) * k}
                opacity={cut ? 0.6 : 0.32}
                className={cut ? 'city-flow' : undefined}
                style={cut ? { strokeDasharray: `${4 * k} ${6 * k}` } : undefined}
                pointerEvents="none"
              />
            )
          })}

        {/* ---- network links ---- */}
        {layer === 'network' &&
          network.map((l, i) => {
            const s = byId.get(l.source)
            const t = byId.get(l.target)
            if (!s || !t) return null
            return (
              <line
                key={`n${i}`}
                x1={s.x}
                y1={s.y}
                x2={t.x}
                y2={t.y}
                stroke={l.weak ? 'var(--risk)' : 'var(--accent)'}
                strokeWidth={(l.weak ? 1.4 : 1) * k}
                opacity={l.weak ? 0.6 : 0.25}
                pointerEvents="none"
              />
            )
          })}

        {/* ---- attack path ---- */}
        {path ? (
          <g pointerEvents="none">
            <g transform={`translate(${INTERNET[0]} ${INTERNET[1]})`}>
              <circle r={15 * k} fill="var(--surface)" stroke="var(--crit)" strokeWidth={1.5 * k} />
              <path
                d={GLOBE_GLYPH}
                transform={`translate(${-9 * k} ${-9 * k}) scale(${0.75 * k})`}
                fill="none"
                stroke="var(--crit)"
                strokeWidth={1.8}
                strokeLinecap="round"
              />
              <text
                y={-22 * k}
                textAnchor="middle"
                fontSize={12 * k}
                fill="var(--ink)"
                fontWeight={600}
                paintOrder="stroke"
                stroke="var(--sea)"
                strokeWidth={3 * k}
              >
                Internet
              </text>
            </g>
            {segments.slice(0, path.revealed).map((s, i) => {
              const blocked = path.blockedAt != null && i >= path.blockedAt
              return (
                <path
                  key={`p${i}`}
                  d={s.d}
                  pathLength={1}
                  fill="none"
                  stroke={blocked ? 'var(--good)' : 'var(--crit)'}
                  strokeWidth={(blocked ? 2 : 2.6) * k}
                  strokeLinecap="round"
                  className={blocked ? undefined : 'city-draw'}
                  strokeDasharray={blocked ? '0.03 0.025' : undefined}
                  opacity={blocked ? 0.9 : 1}
                />
              )
            })}
            {path.revealed > 0 && path.revealed <= segments.length ? (
              <Packet seg={segments[path.revealed - 1]} k={k} />
            ) : null}
          </g>
        ) : null}

        {/* ---- assets ---- */}
        {assets.map((a) => {
          const st = states?.get(a.id)
          const dim = dimmed(a.id) && !st
          const r = 13.5 * k
          return (
            <g
              key={a.id}
              transform={`translate(${a.x} ${a.y})`}
              opacity={dim ? 0.35 : 1}
              className="cursor-pointer"
              data-asset={a.id}
              data-state={st ?? 'normal'}
              onPointerEnter={(e) => setHover({ id: a.id, x: e.clientX, y: e.clientY })}
              onPointerMove={(e) => setHover({ id: a.id, x: e.clientX, y: e.clientY })}
              onPointerLeave={() => setHover(null)}
              onPointerUp={(e) => {
                if (drag.current?.moved) return
                e.stopPropagation()
                drag.current = null
                onSelect(a.id)
              }}
            >
              <circle r={r * 2.2} fill="transparent" />
              {st === 'compromised' ? (
                <circle r={r} fill="var(--crit)" className="city-pulse" opacity={0.6} />
              ) : null}
              {st === 'evidence' ? (
                <circle r={r} fill="var(--crit)" className="city-pulse" opacity={0.5} />
              ) : null}
              {st === 'down' ? (
                <circle
                  key={`pop${a.id}`}
                  r={r}
                  fill="none"
                  stroke="var(--warn)"
                  strokeWidth={2 * k}
                  className="city-pop"
                />
              ) : null}
              {selected === a.id ? (
                <circle r={r + 5 * k} fill="none" stroke="var(--accent)" strokeWidth={2 * k} />
              ) : null}
              <circle
                r={r}
                fill={
                  st === 'compromised' ? 'var(--crit)' : st === 'down' ? 'var(--bg)' : 'var(--node)'
                }
                stroke={
                  st === 'compromised'
                    ? 'var(--crit)'
                    : st === 'down'
                      ? 'var(--warn)'
                      : st === 'protected'
                        ? 'var(--good)'
                        : st === 'evidence'
                          ? 'var(--crit)'
                          : 'var(--line2)'
                }
                strokeWidth={(st && st !== 'down' ? 2 : 1.3) * k}
                strokeDasharray={st === 'down' ? `${2.5 * k} ${2 * k}` : undefined}
              />
              <path
                d={SECTOR_GLYPH[a.sector]}
                transform={`translate(${-8.5 * k} ${-8.5 * k}) scale(${(17 / 24) * k})`}
                fill="none"
                stroke={
                  st === 'compromised' ? '#fff' : st === 'down' ? 'var(--warn)' : 'var(--ink)'
                }
                strokeWidth={2.1}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              {st === 'protected' ? (
                <g transform={`translate(${6 * k} ${-14 * k})`}>
                  <circle r={7 * k} fill="var(--good)" />
                  <path
                    d={SHIELD_GLYPH}
                    transform={`translate(${-5 * k} ${-5 * k}) scale(${(10 / 24) * k})`}
                    fill="none"
                    stroke="var(--bg)"
                    strokeWidth={2.6}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </g>
              ) : null}
            </g>
          )
        })}

        {/* ---- labels (selective: the story's assets, the top risks, the selection) ---- */}
        {placedLabels.map((l) => (
          <text
            key={`l${l.id}`}
            x={l.x}
            y={l.y}
            textAnchor={l.anchor}
            fontSize={18 * k}
            fontWeight={600}
            fill="var(--ink)"
            stroke="var(--sea)"
            strokeWidth={4.5 * k}
            strokeLinejoin="round"
            paintOrder="stroke"
            pointerEvents="none"
            className="city-fade-in"
          >
            {byId.get(l.id)?.name}
          </text>
        ))}
      </svg>

      {/* zoom controls */}
      <div className="absolute right-4 top-4 flex flex-col overflow-hidden rounded-r2 border border-line2 bg-surface/90 shadow-lg backdrop-blur">
        <button
          type="button"
          aria-label="Zoom in"
          className="h-8 w-8 text-ink2 hover:bg-hover hover:text-ink"
          onClick={() => zoomBy(0.7)}
        >
          +
        </button>
        <button
          type="button"
          aria-label="Zoom out"
          className="h-8 w-8 border-t border-line text-ink2 hover:bg-hover hover:text-ink"
          onClick={() => zoomBy(1.4)}
        >
          −
        </button>
        <button
          type="button"
          aria-label="Show the whole city"
          title="Whole city"
          className="h-8 w-8 border-t border-line text-[11px] text-ink2 hover:bg-hover hover:text-ink"
          onClick={() => animateTo(full)}
        >
          ⤢
        </button>
      </div>

      {hover && tipAsset && renderTip ? (
        <div
          className="pointer-events-none fixed z-[60] w-[260px] rounded-r2 border border-line2 bg-surface2 px-3 py-2.5 text-[13px] shadow-xl"
          style={{ left: hover.x + 16, top: hover.y + 12 }}
          role="tooltip"
        >
          {renderTip(tipAsset.id)}
        </div>
      ) : null}
      {children}
    </div>
  )
}
