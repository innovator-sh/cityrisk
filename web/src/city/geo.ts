/**
 * Base map of the synthetic, Mumbai-like city: an equirectangular projection, a stylised coastline
 * drawn around the generator's coordinates (every asset sits on land, at least ~1 km from the
 * shore), and decorative layers (street blocks, lakes, a park, rail lines, district names). None of
 * it is survey data; it only gives the 90 assets a recognisable city to sit in. No tiles, so the
 * map works offline.
 */

export type LonLat = [number, number]

/** The window the map shows (degrees). The coast runs inside it on all sides but the north. */
export const VIEW = { lon0: 72.735, lon1: 72.99, lat0: 19.19, lat1: 18.915 } as const
const K = Math.cos((19.05 * Math.PI) / 180) // shrink longitude to keep shapes true at this latitude
export const W = 1000
const S = W / ((VIEW.lon1 - VIEW.lon0) * K)
export const H = Math.round((VIEW.lat0 - VIEW.lat1) * S)

export const project = (lat: number, lon: number): [number, number] => [
  (lon - VIEW.lon0) * K * S,
  (VIEW.lat0 - lat) * S,
]
const P = ([lon, lat]: LonLat) => project(lat, lon)

// ---- shapes (lon, lat) ---------------------------------------------------------------------------

const LAND: LonLat[] = [
  [72.772, 18.928],
  [72.79, 18.921],
  [72.812, 18.924],
  [72.835, 18.93],
  [72.852, 18.937],
  [72.866, 18.944],
  [72.874, 18.95],
  [72.892, 18.948],
  [72.912, 18.946],
  [72.935, 18.95],
  [72.952, 18.962],
  [72.958, 18.985],
  [72.955, 19.005],
  [72.958, 19.03],
  [72.962, 19.055],
  [72.96, 19.08],
  [72.952, 19.105],
  [72.955, 19.13],
  [72.962, 19.16],
  [72.968, 19.2],
  [72.776, 19.2],
  [72.783, 19.17],
  [72.778, 19.14],
  [72.77, 19.12],
  [72.766, 19.095],
  [72.764, 19.07],
  [72.765, 19.04],
  [72.763, 19.015],
  [72.765, 18.985],
  [72.764, 18.96],
  [72.768, 18.94],
]
const MAINLAND: LonLat[] = [
  [72.986, 18.9],
  [72.978, 18.94],
  [72.974, 18.985],
  [72.978, 19.03],
  [72.975, 19.07],
  [72.971, 19.12],
  [72.976, 19.16],
  [72.98, 19.2],
  [73.02, 19.2],
  [73.02, 18.9],
]

interface Ellipse {
  lon: number
  lat: number
  rx: number
  ry: number
}
const ISLAND: Ellipse = { lon: 72.93, lat: 18.93, rx: 0.007, ry: 0.005 }
const LAKES: Ellipse[] = [
  { lon: 72.94, lat: 19.125, rx: 0.009, ry: 0.006 },
  { lon: 72.895, lat: 19.18, rx: 0.012, ry: 0.007 },
]
const PARKS: Ellipse[] = [
  { lon: 72.825, lat: 19.175, rx: 0.02, ry: 0.012 },
  { lon: 72.8, lat: 18.957, rx: 0.006, ry: 0.004 },
]

const RAIL: LonLat[][] = [
  // western line along the west side, central line bending north-east, harbour branch to the mainland
  [
    [72.826, 18.93],
    [72.818, 18.965],
    [72.832, 19.0],
    [72.842, 19.04],
    [72.844, 19.09],
    [72.85, 19.2],
  ],
  [
    [72.836, 18.935],
    [72.842, 18.975],
    [72.856, 19.015],
    [72.885, 19.065],
    [72.912, 19.12],
    [72.934, 19.2],
  ],
  [
    [72.856, 19.015],
    [72.9, 19.028],
    [72.94, 19.032],
    [72.99, 19.036],
  ],
]
const ROADS: LonLat[][] = [
  [
    [72.79, 18.93],
    [72.795, 18.98],
    [72.805, 19.04],
    [72.81, 19.1],
    [72.815, 19.2],
  ],
  [
    [72.86, 18.95],
    [72.875, 19.0],
    [72.9, 19.05],
    [72.92, 19.1],
    [72.94, 19.2],
  ],
  [
    [72.77, 19.06],
    [72.83, 19.065],
    [72.89, 19.07],
    [72.958, 19.075],
  ],
  [
    [72.77, 18.99],
    [72.83, 18.995],
    [72.9, 18.99],
    [72.955, 18.99],
  ],
  [
    [72.78, 19.13],
    [72.85, 19.125],
    [72.9, 19.14],
    [72.958, 19.15],
  ],
]

export interface MapLabel {
  text: string
  x: number
  y: number
}
const lbl = (text: string, lat: number, lon: number): MapLabel => {
  const [x, y] = project(lat, lon)
  return { text, x, y }
}
export const DISTRICTS: MapLabel[] = [
  lbl('Business district', 18.935, 72.81),
  lbl('Central city', 19.012, 72.8),
  lbl('Industrial east', 19.018, 72.937),
  lbl('Midtown', 19.075, 72.82),
  lbl('Northern lakes', 19.155, 72.94),
  lbl('Western suburbs', 19.12, 72.79),
]
export const WATERS: MapLabel[] = [
  lbl('Arabian Sea', 19.1, 72.748),
  lbl('Harbour', 18.925, 72.895),
  lbl('Creek', 19.09, 72.9665),
]
/** Where an attack from outside starts: offshore, so the first hop visibly crosses the coast. */
export const INTERNET = project(19.045, 72.745)

// ---- path helpers --------------------------------------------------------------------------------

const f = (n: number) => n.toFixed(1)

/** A closed Catmull-Rom spline through the points: an organic coastline from a few vertices. */
function smoothClosed(pts: [number, number][]): string {
  const n = pts.length
  let d = `M${f(pts[0][0])},${f(pts[0][1])}`
  for (let i = 0; i < n; i++) {
    const p0 = pts[(i - 1 + n) % n]
    const p1 = pts[i]
    const p2 = pts[(i + 1) % n]
    const p3 = pts[(i + 2) % n]
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
    d += `C${f(c1[0])},${f(c1[1])} ${f(c2[0])},${f(c2[1])} ${f(p2[0])},${f(p2[1])}`
  }
  return `${d}Z`
}

function smoothOpen(pts: [number, number][]): string {
  let d = `M${f(pts[0][0])},${f(pts[0][1])}`
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)]
    const p1 = pts[i]
    const p2 = pts[i + 1]
    const p3 = pts[Math.min(pts.length - 1, i + 2)]
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
    d += `C${f(c1[0])},${f(c1[1])} ${f(c2[0])},${f(c2[1])} ${f(p2[0])},${f(p2[1])}`
  }
  return d
}

function ellipsePath(e: Ellipse): string {
  const [cx, cy] = project(e.lat, e.lon)
  const rx = e.rx * K * S
  const ry = e.ry * S
  return `M${f(cx - rx)},${f(cy)}a${f(rx)},${f(ry)} 0 1,0 ${f(2 * rx)},0a${f(rx)},${f(ry)} 0 1,0 ${f(-2 * rx)},0Z`
}

const inEllipse = (x: number, y: number, e: Ellipse, pad = 1): boolean => {
  const [cx, cy] = project(e.lat, e.lon)
  const rx = e.rx * K * S * pad
  const ry = e.ry * S * pad
  return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1
}

function inPolygon(x: number, y: number, poly: [number, number][]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i]
    const [xj, yj] = poly[j]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

/** Deterministic noise (mulberry32), so the street texture is the same on every load. */
function rng(seed: number) {
  let a = seed
  return () => {
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const LAND_XY = LAND.map(P)

/**
 * City blocks: a street grid (two districts at slightly different angles) clipped to the land and
 * kept out of lakes and parks, as one path so it costs a single DOM node.
 */
function blocks(): string {
  const rand = rng(19)
  const cell = 15
  let d = ''
  const grids = [
    { angle: -0.16, yMin: 520, yMax: H + 40 }, // south: the old city grid
    { angle: 0.07, yMin: -40, yMax: 520 }, // north: the suburbs
  ]
  for (const g of grids) {
    const cos = Math.cos(g.angle)
    const sin = Math.sin(g.angle)
    const cx = W / 2
    const cy = (g.yMin + g.yMax) / 2
    const span = 1300
    for (let u = -span / 2; u < span / 2; u += cell) {
      for (let v = -span / 2; v < span / 2; v += cell) {
        const gap = 3 + rand() * 2.2
        const w = cell - gap
        const h = cell - gap * (0.8 + rand() * 0.6)
        const corners: [number, number][] = [
          [u, v],
          [u + w, v],
          [u + w, v + h],
          [u, v + h],
        ].map(([a, b]) => [cx + a * cos - b * sin, cy + a * sin + b * cos])
        const mx = corners.reduce((s, c) => s + c[0], 0) / 4
        const my = corners.reduce((s, c) => s + c[1], 0) / 4
        if (my < g.yMin || my >= g.yMax) continue
        if (!corners.every(([x, y]) => inPolygon(x, y, LAND_XY))) continue
        if ([...LAKES, ...PARKS].some((e) => inEllipse(mx, my, e, 1.25))) continue
        if (rand() < 0.12) continue // a plaza or a vacant plot now and then
        d += `M${f(corners[0][0])},${f(corners[0][1])}L${f(corners[1][0])},${f(corners[1][1])}L${f(corners[2][0])},${f(corners[2][1])}L${f(corners[3][0])},${f(corners[3][1])}Z`
      }
    }
  }
  return d
}

/** Every path the base map draws, computed once. */
export const BASE = {
  land: smoothClosed(LAND_XY),
  mainland: smoothClosed(MAINLAND.map(P)),
  island: ellipsePath(ISLAND),
  lakes: LAKES.map(ellipsePath).join(''),
  parks: PARKS.map(ellipsePath).join(''),
  blocks: blocks(),
  rail: RAIL.map((l) => smoothOpen(l.map(P))),
  roads: ROADS.map((l) => smoothOpen(l.map(P))),
}

// ---- asset positions -----------------------------------------------------------------------------

export interface Placed {
  id: string
  x: number
  y: number
}

/**
 * Project the assets and nudge apart the few that would overlap (they share a cluster centre in
 * the generator), so every asset stays clickable. Deterministic: same input, same layout.
 */
export function placeAssets(
  items: { id: string; lat: number; lon: number }[],
  minGap = 21,
): Placed[] {
  const pts = items
    .map((a) => {
      const [x, y] = project(a.lat, a.lon)
      return { id: a.id, x, y }
    })
    .sort((a, b) => a.id.localeCompare(b.id))
  for (let iter = 0; iter < 60; iter++) {
    let moved = false
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[j].x - pts[i].x
        const dy = pts[j].y - pts[i].y
        const dist = Math.hypot(dx, dy)
        if (dist >= minGap) continue
        const push = (minGap - dist) / 2 + 0.01
        const ux = dist > 0.001 ? dx / dist : 1
        const uy = dist > 0.001 ? dy / dist : 0
        pts[i].x -= ux * push
        pts[i].y -= uy * push
        pts[j].x += ux * push
        pts[j].y += uy * push
        moved = true
      }
    }
    if (!moved) break
  }
  return pts
}
