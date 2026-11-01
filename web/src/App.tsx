import { useEffect, useRef } from 'react'
import { useAssets, useHealth, useTimeline } from './api/hooks'
import { CityPage } from './city/CityPage'
import { PanelBoundary } from './components/PanelBoundary'
import { ActivityPage } from './layout/ActivityPage'
import { Nav } from './layout/Nav'
import { Topbar } from './layout/Topbar'
import { LivePage } from './pages/LivePage'
import { ModelPage } from './pages/ModelPage'
import { PrioritiesPage } from './pages/PrioritiesPage'
import { StartPage } from './pages/StartPage'
import { AssetSheet } from './sheet/AssetSheet'
import { ActivityProvider, useActivity } from './state/activity'
import { SelectionProvider } from './state/selection'
import { useRoute, type Route } from './useRoute'

/**
 * Seeds the activity log with the signals the API already returned at load: the feed cache being
 * verified and the exploited-flaw matches. Runs once; later events come from user actions.
 */
function useSeedActivity() {
  const health = useHealth()
  const assets = useAssets()
  const timeline = useTimeline()
  const { log } = useActivity()
  const seededFeeds = useRef(false)
  const seededKev = useRef(false)
  // The feed event needs only /health; KEV matches come from the timeline route (P5), so the
  // page still has its first event when that route is not served yet.
  useEffect(() => {
    if (seededFeeds.current || !health.data) return
    seededFeeds.current = true
    log({
      kind: 'feeds',
      title: 'Feed cache verified',
      detail: health.data.feeds.map((f) => f.name).join(', '),
      source: 'FEED',
      status: 'OK',
    })
  }, [health.data, log])
  useEffect(() => {
    if (seededKev.current || !assets.data || !timeline.data) return
    seededKev.current = true
    const names = new Map(assets.data.map((a) => [a.asset_id, a.name]))
    const seen = new Set<string>()
    for (const k of timeline.data.kev_markers) {
      if (seen.has(k.asset_id) || seen.size >= 2) continue
      seen.add(k.asset_id)
      log({
        kind: 'flaw',
        title: `Exploited flaw matched on ${names.get(k.asset_id) ?? k.asset_id}`,
        detail: `${k.cve_id} is on the CISA exploited list`,
        source: 'FEED',
        assetId: k.asset_id,
        status: 'Info',
      })
    }
  }, [assets.data, timeline.data, log])
}

function Page({ route }: { route: Route }) {
  if (route === 'city') return <CityPage />
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[1180px] px-10 pb-20 pt-10">
        {route === 'start' ? <StartPage /> : null}
        {route === 'priorities' ? <PrioritiesPage /> : null}
        {route === 'live' ? <LivePage /> : null}
        {route === 'model' ? <ModelPage /> : null}
        {route === 'activity' ? <ActivityPage /> : null}
      </div>
    </div>
  )
}

function Shell() {
  const route = useRoute()
  useSeedActivity()
  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <Topbar />
      <div className="grid min-h-0 flex-1 grid-cols-[238px_minmax(0,1fr)] max-[1360px]:grid-cols-[64px_minmax(0,1fr)]">
        <Nav route={route} />
        <main className="min-h-0 min-w-0">
          <PanelBoundary name={route}>
            <Page route={route} />
          </PanelBoundary>
        </main>
      </div>
      <PanelBoundary name="asset details">
        <AssetSheet />
      </PanelBoundary>
    </div>
  )
}

export default function App() {
  return (
    <ActivityProvider>
      <SelectionProvider>
        <Shell />
      </SelectionProvider>
    </ActivityProvider>
  )
}
