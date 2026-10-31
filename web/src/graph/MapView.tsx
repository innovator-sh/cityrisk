import { useEffect, useMemo, useState } from 'react'
import type { GeoJsonObject } from 'geojson'
import type { LatLngBoundsExpression } from 'leaflet'
import { CircleMarker, GeoJSON, MapContainer, Polyline, Tooltip, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { useAssets, useCity, useTimeline } from '../api/hooks'
import { SECTOR_LABEL } from '../format'
import { useSelection } from '../state/selection'
import { useTokens } from './tokens'

const HEIGHT = 440
/** Gateways ranked this high are drawn as risk (ember); everything else stays neutral. */
const HOT_RANK = 6

function Fit({ bounds }: { bounds: LatLngBoundsExpression }) {
  const map = useMap()
  useEffect(() => {
    map.fitBounds(bounds, { padding: [24, 24] })
  }, [map, bounds])
  return null
}

/**
 * Offline map (P6-5): no tiles. A schematic outline and a graticule sit behind the assets at their
 * synthetic coordinates, so it works with the network off. Rings mark the assets a replay targets.
 */
export function MapView() {
  const { open } = useSelection()
  const tokens = useTokens()
  const assets = useAssets({ sort: 'gateway_value' })
  const city = useCity()
  const timeline = useTimeline()
  const [outline, setOutline] = useState<GeoJsonObject | null>(null)
  const [sector, setSector] = useState<string>('all')

  useEffect(() => {
    let live = true
    fetch('/geo/mumbai_outline.geojson')
      .then((r) => r.json() as Promise<GeoJsonObject>)
      .then((g) => live && setOutline(g))
      .catch(() => live && setOutline(null))
    return () => {
      live = false
    }
  }, [])

  const rows = useMemo(() => assets.data ?? [], [assets.data])
  const replayTargets = useMemo(
    () => new Set((timeline.data?.points ?? []).map((p) => p.asset_id)),
    [timeline.data],
  )
  const bounds = useMemo<LatLngBoundsExpression>(() => {
    const lats = rows.map((r) => r.lat)
    const lons = rows.map((r) => r.lon)
    return lats.length
      ? [
          [Math.min(...lats), Math.min(...lons)],
          [Math.max(...lats), Math.max(...lons)],
        ]
      : [
          [18.9, 72.78],
          [19.3, 72.98],
        ]
  }, [rows])
  const grid = useMemo(() => {
    const lines: [number, number][][] = []
    for (let la = 18.9; la <= 19.31; la += 0.05)
      lines.push([
        [la, 72.7],
        [la, 73.05],
      ])
    for (let lo = 72.75; lo <= 73.01; lo += 0.05)
      lines.push([
        [18.85, lo],
        [19.35, lo],
      ])
    return lines
  }, [])
  const counts = city.data?.sector_counts ?? {}

  return (
    <div className="grid md:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div style={{ height: HEIGHT }} className="relative isolate">
        <MapContainer
          bounds={bounds}
          style={{ height: HEIGHT, background: tokens.surface }}
          zoomControl
          attributionControl={false}
          scrollWheelZoom={false}
          aria-label="Map of the assets at their synthetic coordinates"
        >
          <Fit bounds={bounds} />
          {grid.map((l, i) => (
            <Polyline key={i} positions={l} pathOptions={{ color: tokens.line, weight: 1 }} />
          ))}
          {outline ? (
            <GeoJSON
              data={outline}
              style={{
                color: tokens.line2,
                weight: 1.5,
                fillColor: tokens.line,
                fillOpacity: 0.35,
              }}
            />
          ) : null}
          {rows.map((a) => {
            const hot = a.rank <= HOT_RANK
            const dim = sector !== 'all' && a.sector !== sector
            const color = hot ? tokens.risk : tokens.ink2
            return (
              <CircleMarker
                key={a.asset_id}
                center={[a.lat, a.lon]}
                radius={hot ? 7 : a.sector === 'health' ? 6 : 4}
                pathOptions={{
                  color: replayTargets.has(a.asset_id) ? tokens.accent : color,
                  weight: replayTargets.has(a.asset_id) ? 2.5 : a.sector === 'health' ? 1.6 : 0,
                  fillColor: a.sector === 'health' && !hot ? tokens.surface : color,
                  fillOpacity: dim ? 0.1 : a.sector === 'health' && !hot ? 1 : 0.95,
                  opacity: dim ? 0.15 : 1,
                }}
                eventHandlers={{ click: () => open(a.asset_id) }}
              >
                <Tooltip direction="top">{a.name}</Tooltip>
              </CircleMarker>
            )
          })}
        </MapContainer>
      </div>
      <div className="flex flex-col gap-0.5 border-l border-line p-4">
        <div className="mb-2 text-[13px] text-ink3">Show</div>
        {['all', ...Object.keys(SECTOR_LABEL).filter((s) => counts[s as keyof typeof counts])].map(
          (s) => (
            <button
              key={s}
              type="button"
              onClick={() => setSector(s)}
              aria-pressed={sector === s}
              className={`flex h-9 items-center justify-between rounded-r1 px-3 text-left text-[14px] hover:bg-hover ${
                sector === s ? 'bg-hover font-medium text-ink' : 'text-ink2'
              }`}
            >
              <span>{s === 'all' ? 'All sectors' : SECTOR_LABEL[s]}</span>
              <span className="text-ink3">
                {s === 'all'
                  ? (city.data?.asset_count ?? '')
                  : (counts[s as keyof typeof counts] ?? '')}
              </span>
            </button>
          ),
        )}
        <p className="mt-auto pt-4 text-[12.5px] text-ink3">
          Coordinates are synthetic. The map is a plain grid, so it needs no tiles and works
          offline.
        </p>
      </div>
    </div>
  )
}
