import { useEffect, useMemo, useRef, useState } from 'react'
import { useAssets, useCity } from '../api/hooks'
import type { AssetSummary, Sector } from '../api/types'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { fmtPct, fmtPhe, fmtProb, SECTOR_LABEL } from '../format'
import { CityMap, type AssetState, type Layer } from './CityMap'
import { Glyph, SimPanel, type Defence } from './SimPanel'
import { countNum, fmtClock, stepsDown } from './story'
import { useAttackSim, type AttackSim } from './useAttackSim'
import { useCityData } from './useCityData'
import { clearHashParams, useHashParams } from '../useHashParams'

const LAYERS: { id: Layer; label: string }[] = [
  { id: 'risk', label: 'Risk' },
  { id: 'supply', label: 'Supply lines' },
  { id: 'network', label: 'Network' },
]
const LEVEL = { baseline: 'Normal', elevated: 'Elevated', high: 'High' } as const
const COLUMN = 260 // map overlay column (layers and legend), px

function Headline({ sim, onReplay }: { sim: AttackSim; onReplay: () => void }) {
  const city = useCity()
  const c = city.data
  if (sim.cascade && (sim.phase === 'outage' || sim.phase === 'done'))
    return <TimeBar sim={sim} onReplay={onReplay} />
  return (
    <div className="flex h-[68px] items-center gap-6 border-b border-line bg-bg px-5">
      <div title="PHE: person-hours of essential service expected to be lost over 24 hours, across thousands of simulated attacks">
        <p className="text-[11.5px] font-semibold uppercase tracking-[0.08em] text-ink2">
          City risk
        </p>
        <p className="flex items-baseline gap-2">
          <span className="text-[20px] font-semibold leading-tight">
            {c ? <Num n={c.city_risk} format={fmtPhe} unit="PHE" /> : '…'}
          </span>
          {c?.band ? (
            <span className="text-[12.5px] text-ink2">
              likely <Num n={c.band.p10} format={fmtPhe} /> to{' '}
              <Num n={c.band.p90} format={fmtPhe} />
            </span>
          ) : null}
        </p>
      </div>
      <span className="h-9 w-px bg-line" aria-hidden />
      <div>
        <p className="text-[11.5px] font-semibold uppercase tracking-[0.08em] text-ink2">
          Threat level
        </p>
        <p className="flex items-center gap-2 text-[20px] font-semibold leading-tight">
          <span
            className={`h-2.5 w-2.5 rounded-full ${c?.threat_level.level === 'high' ? 'bg-crit' : c?.threat_level.level === 'elevated' ? 'bg-warn' : 'bg-good'}`}
            aria-hidden
          />
          {c ? LEVEL[c.threat_level.level] : '…'}
          <ProvenanceMark
            badge={{
              kind: 'ASSUMPTION',
              detail: 'threat_level_ratios: elevated at 1.1 x baseline, high at 1.3 x',
            }}
          />
        </p>
      </div>
    </div>
  )
}

function Layers({ layer, onLayer }: { layer: Layer; onLayer: (l: Layer) => void }) {
  return (
    <div className="pointer-events-auto rounded-r2 border border-line2 bg-surface/95 p-3 shadow-lg backdrop-blur">
      <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-ink2">
        Show on the map
      </p>
      <div
        className="mt-2 grid grid-cols-3 gap-1 rounded-r2 bg-surface2 p-1"
        role="tablist"
        aria-label="Map layer"
      >
        {LAYERS.map((l) => (
          <button
            key={l.id}
            type="button"
            role="tab"
            aria-selected={layer === l.id}
            onClick={() => onLayer(l.id)}
            className={`h-8 rounded-r1 text-[13px] font-medium ${layer === l.id ? 'bg-accent-bg text-white' : 'text-ink hover:bg-hover'}`}
          >
            {l.label}
          </button>
        ))}
      </div>
    </div>
  )
}

function Legend({ layer, sim, sectors }: { layer: Layer; sim: AttackSim; sectors: Sector[] }) {
  const simOn = sim.phase !== 'idle'
  return (
    <div className="pointer-events-auto rounded-r2 border border-line2 bg-surface/95 p-3 text-[13px] text-ink shadow-lg backdrop-blur">
      <ul className="grid grid-cols-2 gap-x-3 gap-y-1.5">
        {sectors.map((s) => (
          <li key={s} className="flex items-center gap-1.5 text-ink">
            <span className="flex h-5 w-5 items-center justify-center rounded-full border border-line2 bg-surface2">
              <Glyph sector={s} className="h-3 w-3" />
            </span>
            <span className="truncate">{s === 'iccc_iot' ? 'Smart city' : SECTOR_LABEL[s]}</span>
          </li>
        ))}
      </ul>
      <div className="mt-2.5 space-y-1.5 border-t border-line pt-2.5 text-ink">
        {simOn ? (
          <>
            <p className="flex items-center gap-2">
              <span className="h-3 w-3 rounded-full bg-crit" /> Taken over by the attacker
            </p>
            <p className="flex items-center gap-2">
              <span className="h-3 w-3 rounded-full border-[1.5px] border-dashed border-warn" /> Out
              of service
            </p>
            <p className="flex items-center gap-2">
              <span className="h-0.5 w-4 bg-warn" /> Supply cut
            </p>
            <p className="flex items-center gap-2">
              <span className="h-3 w-3 rounded-full border-2 border-good" /> Hardened by a fix
            </p>
          </>
        ) : layer === 'risk' ? (
          <p className="flex items-center gap-2">
            <span className="relative h-4 w-4 flex-none">
              <span className="absolute inset-0 rounded-full bg-risk/30" />
              <span className="absolute inset-[5px] rounded-full bg-risk/70" />
            </span>
            Glow: city risk that flows through the asset
          </p>
        ) : layer === 'supply' ? (
          <p className="flex items-center gap-2">
            <span className="h-px w-4 bg-ink3" /> Power, water, telecom or control supply
          </p>
        ) : (
          <>
            <p className="flex items-center gap-2">
              <span className="h-0.5 w-4 bg-risk" /> Flat link: no segmentation
            </p>
            <p className="flex items-center gap-2">
              <span className="h-px w-4 bg-accent" /> Segmented link
            </p>
          </>
        )}
      </div>
    </div>
  )
}

function TimeBar({ sim, onReplay }: { sim: AttackSim; onReplay: () => void }) {
  const c = sim.cascade
  const counts = useMemo(() => stepsDown(c), [c])
  if (!c || (sim.phase !== 'outage' && sim.phase !== 'done')) return null
  const n = counts.length
  const max = Math.max(1, ...counts)
  const w = 380
  const h = 28
  const pts = counts.map((v, i) => `${(i / Math.max(1, n - 1)) * w},${h - (v / max) * (h - 2)}`)
  const cursor = (sim.step / Math.max(1, n - 1)) * w
  const step = c.steps[sim.step]
  return (
    <div
      className="flex h-[68px] items-center gap-5 border-b border-line bg-bg px-5"
      data-testid="time-bar"
    >
      <button
        type="button"
        onClick={sim.toggle}
        aria-label={sim.playing ? 'Pause' : 'Play'}
        className="flex h-9 w-9 flex-none items-center justify-center rounded-full bg-accent-bg text-white hover:brightness-110"
      >
        {sim.playing ? (
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden>
            <path d="M7 5h3v14H7zM14 5h3v14h-3z" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden>
            <path d="M8 5l11 7-11 7z" />
          </svg>
        )}
      </button>
      <div className="min-w-[118px] flex-none">
        <p className="text-[11.5px] font-semibold uppercase tracking-[0.08em] text-ink2">
          After break-in
        </p>
        <p className="text-[17px] font-semibold leading-tight">
          {step ? <Num n={step.t} format={fmtClock} /> : '…'}
        </p>
      </div>
      <div className="relative" style={{ width: w }}>
        <svg
          width={w}
          height={h}
          className="block overflow-visible"
          aria-label="Assets out of service over the 24 hours"
        >
          <polygon points={`0,${h} ${pts.join(' ')} ${w},${h}`} fill="var(--warn)" opacity={0.18} />
          <polyline points={pts.join(' ')} fill="none" stroke="var(--warn)" strokeWidth={2} />
          <line x1={cursor} x2={cursor} y1={-4} y2={h} stroke="var(--ink)" strokeWidth={1.5} />
        </svg>
        <input
          type="range"
          min={0}
          max={n - 1}
          value={sim.step}
          onChange={(e) => sim.scrub(Number(e.target.value))}
          aria-label="Time after the break-in"
          className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
        />
        <div className="mt-1 flex justify-between text-[11px] text-ink2">
          <span>0 h</span>
          <span>12 h</span>
          <span>24 h</span>
        </div>
      </div>
      <div className="min-w-[96px] flex-none text-right">
        <p className="text-[11.5px] font-semibold uppercase tracking-[0.08em] text-ink2">Down</p>
        <p className="text-[17px] font-semibold leading-tight text-warn">
          <Num
            n={countNum(
              step?.down.length ?? 0,
              'Assets out of service at this step of the 24 h cascade (GET /api/cascade)',
            )}
            format={(v) => String(Math.round(v))}
          />
        </p>
      </div>
      <button
        type="button"
        onClick={onReplay}
        className="rounded-r2 border border-line2 px-3 py-1.5 text-[12.5px] font-medium hover:bg-hover"
      >
        Replay
      </button>
    </div>
  )
}

/**
 * The city screen: every asset of the synthetic city on a map, the risk glow, the supply and network
 * layers, and the attack simulation (break-in, 24 h outage, defence) told on the map and in the panel.
 */
export function CityPage() {
  const assetsQ = useAssets({ sort: 'gateway_value' })
  const city = useCityData()
  const sim = useAttackSim()
  const [layer, setLayer] = useState<Layer>('risk')
  const [selected, setSelected] = useState<string | null>(null)
  const [defence, setDefence] = useState<Defence | null>(null)

  const replay = () => {
    setDefence(null)
    sim.replay()
  }
  const assets = useMemo(() => assetsQ.data ?? [], [assetsQ.data])
  const byId = useMemo(() => new Map(assets.map((a) => [a.asset_id, a])), [assets])

  const { assets: mapAssets, supply, network } = city
  const sectors = useMemo(
    () =>
      [...new Set(mapAssets.map((a) => a.sector))].sort((a, b) =>
        SECTOR_LABEL[a].localeCompare(SECTOR_LABEL[b]),
      ),
    [mapAssets],
  )

  // Default target: the riskiest control-system asset (where a break-in turns into an outage).
  const defaultTarget = useMemo(
    () => assets.find((a) => a.zone.startsWith('ot_'))?.asset_id ?? assets[0]?.asset_id ?? null,
    [assets],
  )

  // Deep links from the Start screen: `?simulate=default|<asset>` and `?layer=supply|network|risk`.
  const params = useHashParams()
  const handled = useRef('')
  useEffect(() => {
    const key = params.toString()
    if (!key || handled.current === key) return
    const lay = params.get('layer')
    const target = params.get('simulate')
    if (target) {
      const id = target === 'default' ? defaultTarget : byId.has(target) ? target : null
      if (!id) return // wait for the asset list
      setSelected(null)
      setDefence(null)
      sim.start(id)
    }
    if (lay === 'risk' || lay === 'supply' || lay === 'network') setLayer(lay)
    handled.current = key
    clearHashParams()
  }, [params, defaultTarget, byId, sim])

  // ---- what the map shows for the current moment of the story ----
  const hops = useMemo(() => sim.path?.hops.map((h) => h.asset_id) ?? [], [sim.path])
  const step = sim.cascade?.steps[sim.step]
  const outage = sim.phase === 'outage' || sim.phase === 'done'
  const blockedAt = defence && !defence.result.refusals.length ? defence.segment : null

  const states = useMemo(() => {
    const m = new Map<string, AssetState>()
    if (sim.phase === 'idle') return m
    if (outage && step && blockedAt == null) for (const id of step.down) m.set(id, 'down')
    const shown = outage ? hops.length : sim.revealed
    hops.slice(0, shown).forEach((id, i) => {
      if (blockedAt != null && i >= blockedAt) return
      m.set(id, 'compromised')
    })
    if (defence && !defence.result.refusals.length) {
      const t = defence.action.target
      const id = t.includes('->') ? t.split('->')[1] : t.split(':')[0]
      m.set(id, 'protected')
    }
    return m
  }, [sim.phase, outage, step, hops, sim.revealed, defence, blockedAt])

  const failing = useMemo(
    () => (outage && step && blockedAt == null ? new Set(step.down) : undefined),
    [outage, step, blockedAt],
  )
  const involved = useMemo(() => {
    if (sim.phase === 'idle') return null
    return new Set([...hops, ...(outage && step && blockedAt == null ? step.down : [])])
  }, [sim.phase, hops, outage, step, blockedAt])

  const labels = useMemo(() => {
    if (sim.phase !== 'idle') {
      const extra = sim.target && !hops.includes(sim.target) ? [sim.target] : []
      return [...hops.slice(0, outage ? hops.length : sim.revealed), ...extra]
    }
    const top = assets.slice(0, 5).map((a) => a.asset_id)
    return selected && !top.includes(selected) ? [selected, ...top] : top
  }, [sim.phase, sim.target, hops, outage, sim.revealed, assets, selected])

  const focus =
    sim.phase === 'breakin' || sim.phase === 'loading' ? (hops.length ? hops : null) : null

  const tip = (id: string) => {
    const a: AssetSummary | undefined = byId.get(id)
    if (!a) return null
    return (
      <div>
        <p className="font-semibold">{a.name}</p>
        <p className="text-[12px] text-ink2">{SECTOR_LABEL[a.sector]}</p>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <div>
            <p className="text-[11.5px] text-ink2">Chance of compromise</p>
            <Num n={a.P} format={fmtProb} />
          </div>
          <div>
            <p className="text-[11.5px] text-ink2">Risk removed if secured</p>
            <Num n={a.G_share} format={(v) => fmtPct(v, 1)} />
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="grid h-full grid-cols-[minmax(0,1fr)_384px] grid-rows-[minmax(0,1fr)] max-[1360px]:grid-cols-[minmax(0,1fr)_340px]">
      <div className="grid h-full min-h-0 min-w-0 grid-rows-[auto_minmax(0,1fr)]">
        <Headline sim={sim} onReplay={replay} />
        <div className="relative min-h-0">
          {city.error || assetsQ.isError ? (
            <div className="flex h-full items-center justify-center text-ink2">
              The city could not be loaded. Check that the API is running, then reload.
            </div>
          ) : (
            <CityMap
              assets={mapAssets}
              supply={supply}
              network={network}
              layer={layer}
              states={states}
              path={
                sim.phase !== 'idle' && hops.length
                  ? { hops, revealed: outage ? hops.length : sim.revealed, blockedAt }
                  : null
              }
              failing={failing}
              involved={involved}
              selected={selected}
              labels={labels}
              focus={focus}
              onSelect={(id) => {
                if (sim.phase !== 'idle') return
                setSelected(id)
              }}
              renderTip={tip}
              insetLeft={COLUMN + 28}
            >
              <div
                className="pointer-events-none absolute left-4 top-4 flex flex-col gap-3"
                style={{ width: COLUMN }}
              >
                <Layers layer={layer} onLayer={setLayer} />
                <Legend layer={layer} sim={sim} sectors={sectors} />
              </div>
              {assetsQ.isLoading || city.loading ? (
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-ink2">
                  Loading the city…
                </div>
              ) : null}
            </CityMap>
          )}
        </div>
      </div>
      <SimPanel
        sim={sim}
        assets={assets}
        byId={byId}
        selected={selected}
        onSelect={setSelected}
        defaultTarget={defaultTarget}
        defence={defence}
        onDefended={setDefence}
      />
    </div>
  )
}
