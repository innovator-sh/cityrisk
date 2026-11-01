import { useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { API_MODE, api } from '../api/client'
import { useAssets, useHealth, useSwitchScenario } from '../api/hooks'
import { useScenario } from '../api/scenario'
import { toggleTheme, useTheme } from '../state/theme'
import { Icon } from '../components/Icon'
import { useActivity } from '../state/activity'
import { useSelection } from '../state/selection'
import { useSources } from '../useSources'
import { useRole } from '../state/role'
import { ROLES } from '../roles'

const SCENARIO_LABEL: Record<string, string> = {
  baseline: 'Baseline',
  vendor_compromise: 'Vendor compromise',
  iot_botnet: 'IoT botnet',
  insider_sldc: 'Insider at control room',
}
const scenarioLabel = (id: string) => SCENARIO_LABEL[id] ?? id.replace(/_/g, ' ')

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
      <label className="flex h-9 w-80 items-center gap-2 rounded-r2 border border-line bg-surface px-3 text-ink2 focus-within:border-accent">
        <Icon name="search" />
        <span className="sr-only">Search assets</span>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search assets"
          className="w-full bg-transparent text-[13.5px] text-ink outline-none placeholder:text-ink2"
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
                <span className="text-ink2">{h.asset_id}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

/** Who is using it: links to the Start screen, where the role and its shortcuts live. */
function RoleChip() {
  const role = useRole()
  const r = ROLES.find((x) => x.id === role)
  return (
    <a
      href="#/start"
      className="inline-flex h-9 items-center gap-2 rounded-r2 border border-line2 px-3 text-[13.5px] font-medium text-ink hover:bg-hover"
      title="Your role and shortcuts"
    >
      <Icon name="home" />
      {r ? r.title : 'Choose your role'}
    </a>
  )
}

/** Header: brand, search, role, sources switch, theme, scenario, MOCK flag. */
export function Topbar() {
  const health = useHealth()
  const [sources, toggleSources] = useSources()
  const theme = useTheme()
  const switchScenario = useSwitchScenario()
  const active = useScenario()
  const qc = useQueryClient()
  const { log } = useActivity()
  const scenarios = health.data?.scenarios ?? [active]

  return (
    <header className="relative z-50 flex h-[60px] flex-none items-center gap-4 border-b border-line bg-bg px-6">
      <a href="#/" className="flex w-[214px] flex-none items-center gap-2.5 max-[1360px]:w-auto">
        <span className="flex h-8 w-8 items-center justify-center rounded-r2 bg-accent-bg text-white">
          <Icon name="bars" className="h-[18px] w-[18px]" />
        </span>
        <span className="leading-tight max-[1360px]:hidden">
          <span className="block text-[15px] font-semibold tracking-tight text-ink">CityRisk</span>
          <span className="block text-[11.5px] text-ink2">Synthetic Mumbai digital twin</span>
        </span>
      </a>
      <AssetSearch />
      <div className="ml-auto flex items-center gap-2">
        <RoleChip />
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
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={theme === 'dark' ? 'Switch to the light theme' : 'Switch to the dark theme'}
          title={theme === 'dark' ? 'Light theme' : 'Dark theme'}
          className="inline-flex h-9 w-9 items-center justify-center rounded-r2 border border-transparent text-ink2 hover:bg-hover hover:text-ink"
        >
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
        </button>
        <label className="sr-only" htmlFor="scenario">
          Scenario
        </label>
        <select
          id="scenario"
          className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-[13.5px]"
          value={active}
          onChange={(e) => {
            const name = e.target.value
            switchScenario(name)
            void qc.fetchQuery({ queryKey: ['city', name], queryFn: api.city }).then((c) =>
              log({
                kind: 'scenario',
                title: `Scenario loaded: ${scenarioLabel(name)}`,
                detail: 'Demo city',
                effect: c.city_risk,
                effectFormat: 'phe',
                source: 'SYNTHETIC',
                status: 'Loaded',
              }),
            )
          }}
        >
          {scenarios.map((id) => (
            <option key={id} value={id}>{`Scenario: ${scenarioLabel(id)}`}</option>
          ))}
        </select>
      </div>
    </header>
  )
}
