import { useMemo } from 'react'
import { useGraph } from '../api/hooks'
import type { MapAsset, MapLink } from './CityMap'
import { placeAssets } from './geo'

/** The map's inputs from the two graph routes: placed assets, supply lines and network links. */
export function useCityData() {
  const net = useGraph('network')
  const dep = useGraph('dependency')

  const assets: MapAsset[] = useMemo(() => {
    const nodes = net.data?.elements.nodes ?? []
    const placed = new Map(
      placeAssets(nodes.map((n) => ({ id: n.data.id, lat: n.data.lat, lon: n.data.lon }))).map(
        (p) => [p.id, p],
      ),
    )
    return nodes.map((n) => ({
      id: n.data.id,
      name: n.data.label,
      sector: n.data.sector,
      x: placed.get(n.data.id)?.x ?? 0,
      y: placed.get(n.data.id)?.y ?? 0,
      g: n.data.g_decile.value,
    }))
  }, [net.data])

  const supply: MapLink[] = useMemo(
    () =>
      (dep.data?.elements.edges ?? []).map((e) => ({
        source: e.data.source,
        target: e.data.target,
      })),
    [dep.data],
  )
  const network: MapLink[] = useMemo(
    () =>
      (net.data?.elements.edges ?? []).map((e) => ({
        source: e.data.source,
        target: e.data.target,
        weak: e.data.segmentation === 'flat',
      })),
    [net.data],
  )
  return {
    assets,
    supply,
    network,
    loading: net.isLoading,
    error: net.isError,
  }
}
