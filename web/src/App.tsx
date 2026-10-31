import { useEffect, useRef } from 'react'
import { useAssets, useHealth, useTimeline } from './api/hooks'
import { PanelBoundary } from './components/PanelBoundary'
import { ActivityPage } from './layout/ActivityPage'
import { RecentActivity } from './layout/RecentActivity'
import { Sidebar } from './layout/Sidebar'
import { Topbar } from './layout/Topbar'
import { Finding } from './panels/Finding'
import { FixFirst } from './panels/FixFirst'
import { PlanChart } from './panels/PlanChart'
import { ThreatTimeline } from './panels/ThreatTimeline'
import { TryFix } from './panels/TryFix'
import { UnderTheHood } from './panels/UnderTheHood'
import { AssetSheet } from './sheet/AssetSheet'
import { ActivityProvider, useActivity } from './state/activity'
import { SelectionProvider } from './state/selection'
import { useRoute } from './useRoute'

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

function Overview() {
  return (
    <>
      <PanelBoundary name="headline and graph">
        <Finding />
      </PanelBoundary>
      <PanelBoundary name="priority list">
        <FixFirst />
      </PanelBoundary>
      <PanelBoundary name="what-if panel">
        <TryFix />
      </PanelBoundary>
      <section id="plan" className="mb-16">
        <h2 className="max-w-[30ch] text-[22px] font-semibold leading-tight tracking-tight">
          Fixing by impact beats fixing by CVSS score
        </h2>
        <div className="mt-2">
          <PanelBoundary name="plan chart">
            <PlanChart />
          </PanelBoundary>
        </div>
      </section>
      <section id="threat" className="mb-16">
        <h2 className="max-w-[30ch] text-[22px] font-semibold leading-tight tracking-tight">
          Threat over time
        </h2>
        <div className="mt-2">
          <PanelBoundary name="threat panel">
            <ThreatTimeline />
          </PanelBoundary>
        </div>
      </section>
      <PanelBoundary name="assumptions and model section">
        <UnderTheHood />
      </PanelBoundary>
      <p className="border-t border-line pt-5 text-[13px] text-ink3">
        Synthetic city. Nothing real was scanned. Probabilities are relative, not forecasts.
      </p>
    </>
  )
}

function Shell() {
  const route = useRoute()
  useSeedActivity()

  // A section link followed from the activity screen: wait for the overview to render, then scroll.
  useEffect(() => {
    if (route !== 'overview') return
    const id = window.location.hash.replace('#', '')
    if (id && id !== '/') requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView())
  }, [route])

  return (
    <>
      <Topbar />
      <div
        className={`grid items-start ${route === 'overview' ? 'grid-cols-[216px_minmax(0,1fr)_324px]' : 'grid-cols-[216px_minmax(0,1fr)]'}`}
      >
        <Sidebar route={route} />
        <main className="min-w-0 px-8 pb-20 pt-12">
          {route === 'overview' ? <Overview /> : <ActivityPage />}
        </main>
        {route === 'overview' ? <RecentActivity /> : null}
      </div>
      <PanelBoundary name="asset details">
        <AssetSheet />
      </PanelBoundary>
    </>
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
