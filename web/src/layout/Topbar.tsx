import { useMemo, useState } from 'react'
import { API_MODE } from '../api/client'
import { useAssets, useHealth, useSwitchScenario } from '../api/hooks'
import { Icon } from '../components/Icon'
import { useActivity } from '../state/activity'
import { useSelection } from '../state/selection'
import { useSources } from '../useSources'

const SCENARIOS = [
  { id: 'baseline', label: 'Baseline' },
  { id: 'vendor_compromise', label: 'Vendor compromise' },
  { id: 'iot_botnet', label: 'IoT botnet' },
  { id: 'insider_sldc', label: 'Insider at control room' },
]

function AssetSearch() {
  const assets = useAssets({ sort: 'gateway_value' })
  const { open } = useSelection()
  const [q, setQ] = useState('')
  const hits = useMemo(() => {
    const needle = q.trim().toLowerCase()
    if (!needle) return []
    return (assets.data ?? [])
      .filter(
        (a) => a.name.toLowerCase().includes(needle) || a.asset_id.toLowerCase().includes(needle),
      )
      .slice(0, 6)
  }, [q, assets.data])
  return (
    <div className="relative">
      <label className="flex h-9 w-80 items-center gap-2 rounded-r2 border border-line bg-surface px-3 text-ink3 focus-within:border-accent">
        <Icon name="search" />
        <span className="sr-only">Search assets</span>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search assets"
          className="w-full bg-transparent text-[13.5px] text-ink outline-none placeholder:text-ink3"
          onKeyDown={(e) => {
            if (e.key === 'Enter' && hits[0]) {
              open(hits[0].asset_id)
              setQ('')
            }
          }}
        />
      </label>
      {hits.length ? (
        <ul className="absolute left-0 top-11 z-40 w-80 rounded-r2 border border-line2 bg-surface2 py-1 shadow-xl">
          {hits.map((h) => (
            <li key={h.asset_id}>
              <button
                type="button"
                className="flex w-full items-center justify-between px-3 py-2 text-left text-[13.5px] hover:bg-hover"
                onClick={() => {
                  open(h.asset_id)
                  setQ('')
                }}
              >
                <span>{h.name}</span>
                <span className="text-ink3">{h.asset_id}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

/** Header: brand, search, scenario, sources switch, MOCK flag, replay shortcut. */
export function Topbar() {
  const health = useHealth()
  const [sources, toggleSources] = useSources()
  const scenario = useSwitchScenario()
  const { log } = useActivity()

  return (
    <header className="sticky top-0 z-50 flex h-[60px] items-center gap-4 border-b border-line bg-bg px-6">
      <div className="flex w-[192px] items-center gap-2 text-base font-semibold tracking-tight text-ink">
        <span className="text-accent">
          <Icon name="bars" className="h-[22px] w-[22px]" />
        </span>
        CityRisk
      </div>
      <AssetSearch />
      <div className="ml-auto flex items-center gap-2">
        {API_MODE === 'mock' ? (
          <span
            data-testid="mock-flag"
            title="Numbers come from a recorded snapshot of the engine, not a live API"
            className="rounded-full border border-warn/50 px-3 py-1 text-[12.5px] text-warn"
          >
            Mock data
          </span>
        ) : null}
        <button
          type="button"
          onClick={toggleSources}
          aria-pressed={sources}
          className={`inline-flex h-9 items-center gap-2 rounded-r2 border px-3 text-[13.5px] ${
            sources
              ? 'border-line2 bg-hover text-ink'
              : 'border-transparent text-ink2 hover:bg-hover'
          }`}
        >
          <Icon name="tag" />
          Sources
        </button>
        <label className="sr-only" htmlFor="scenario">
          Scenario
        </label>
        <select
          id="scenario"
          className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-[13.5px]"
          value={health.data?.scenario ?? 'baseline'}
          onChange={(e) => {
            const name = e.target.value
            scenario.mutate(name, {
              onSuccess: (c) =>
                log({
                  kind: 'scenario',
                  title: `Scenario loaded: ${SCENARIOS.find((s) => s.id === name)?.label ?? name}`,
                  detail: 'Demo city',
                  effect: c.city_risk,
                  effectFormat: 'phe',
                  source: 'SYNTHETIC',
                  status: 'Loaded',
                }),
            })
          }}
        >
          {SCENARIOS.map((s) => (
            <option key={s.id} value={s.id}>{`Scenario: ${s.label}`}</option>
          ))}
        </select>
        <a
          href="#threat"
          className="inline-flex h-9 items-center gap-2 rounded-r2 bg-accent-bg px-4 text-[13.5px] font-medium text-white hover:brightness-110"
        >
          <Icon name="play" />
          Replay attack data
        </a>
      </div>
    </header>
  )
}
