import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { describeError } from '../api/client'
import { useExplain, usePlan, useWhatIf } from '../api/hooks'
import type { ActionRef, AssetSummary, WhatIfOut } from '../api/types'
import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import { fmtPct, fmtPhe, fmtProb, fmtProbFine, fmtUrgency, SECTOR_LABEL } from '../format'
import { useActivity } from '../state/activity'
import { useSelection } from '../state/selection'
import { SECTOR_GLYPH } from './glyphs'
import {
  countNum,
  describeAction,
  downBySector,
  fmtClock,
  fmtCount,
  pathSegmentOf,
  planStepOnPath,
  ZONE_STEP,
} from './story'
import type { AttackSim } from './useAttackSim'

export function Glyph({
  sector,
  className = 'h-4 w-4',
}: {
  sector: AssetSummary['sector']
  className?: string
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={SECTOR_GLYPH[sector]} />
    </svg>
  )
}

const Eyebrow = ({ children }: { children: ReactNode }) => (
  <p className="text-[11.5px] font-semibold uppercase tracking-[0.08em] text-ink3">{children}</p>
)

// ---- idle: launch a simulation, see where the risk is -------------------------------------------

function Launcher({
  assets,
  onRun,
  defaultTarget,
}: {
  assets: AssetSummary[]
  onRun: (id: string) => void
  defaultTarget: string | null
}) {
  const [pick, setPick] = useState<string>('')
  const choice = pick || defaultTarget || ''
  const options = assets.slice(0, 12)
  return (
    <section className="rounded-r3 border border-line2 bg-surface p-5">
      <Eyebrow>Attack simulation</Eyebrow>
      <h2 className="mt-2 text-[19px] font-semibold leading-snug tracking-tight">
        What happens if attackers go after
      </h2>
      <label className="sr-only" htmlFor="sim-target">
        Target asset
      </label>
      <select
        id="sim-target"
        value={choice}
        onChange={(e) => setPick(e.target.value)}
        className="mt-3 h-10 w-full rounded-r2 border border-line2 bg-surface2 px-3 text-[14px] font-medium"
      >
        {options.map((a) => (
          <option key={a.asset_id} value={a.asset_id}>
            {a.name} ({SECTOR_LABEL[a.sector]})
          </option>
        ))}
      </select>
      <p className="mt-3 text-[13.5px] leading-relaxed text-ink2">
        We replay the most likely way in from the internet, then let the outage spread through the
        city&apos;s power, water and telecom links for 24 hours.
      </p>
      <button
        type="button"
        disabled={!choice}
        onClick={() => choice && onRun(choice)}
        className="mt-4 inline-flex h-11 w-full items-center justify-center gap-2 rounded-r2 bg-accent-bg text-[14.5px] font-semibold text-white hover:brightness-110 disabled:opacity-50"
      >
        <Icon name="play" />
        Run the attack
      </button>
    </section>
  )
}

function TopRisks({ assets, onPick }: { assets: AssetSummary[]; onPick: (id: string) => void }) {
  return (
    <section className="mt-6">
      <div className="flex items-baseline justify-between">
        <Eyebrow>Where the risk is</Eyebrow>
        <a href="#/priorities" className="text-[12.5px] font-medium text-accent hover:underline">
          All priorities
        </a>
      </div>
      <p className="mt-1.5 text-[13px] text-ink2">
        Share of city risk removed if each asset is secured.
      </p>
      <ul className="mt-3 divide-y divide-line">
        {assets.slice(0, 5).map((a) => (
          <li key={a.asset_id}>
            <button
              type="button"
              onClick={() => onPick(a.asset_id)}
              className="flex w-full items-center gap-3 py-2.5 text-left hover:text-accent"
            >
              <span className="flex h-7 w-7 flex-none items-center justify-center rounded-full border border-line2 bg-surface2 text-ink2">
                <Glyph sector={a.sector} className="h-3.5 w-3.5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13.5px] font-medium">{a.name}</span>
                <span className="block text-[12px] text-ink3">{SECTOR_LABEL[a.sector]}</span>
              </span>
              <span className="text-[13.5px] font-medium">
                <Num n={a.G_share} format={(v) => fmtPct(v, 1)} />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

// ---- a clicked asset ------------------------------------------------------------------------------

function AssetCard({
  asset,
  onClose,
  onRun,
}: {
  asset: AssetSummary
  onClose: () => void
  onRun: (id: string) => void
}) {
  const { open } = useSelection()
  const brief = useExplain(asset.asset_id)
  return (
    <section className="rounded-r3 border border-line2 bg-surface p-5" data-testid="asset-card">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex h-9 w-9 flex-none items-center justify-center rounded-full border border-line2 bg-surface2 text-ink2">
          <Glyph sector={asset.sector} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[17px] font-semibold leading-snug">{asset.name}</h2>
          <p className="text-[13px] text-ink3">
            {SECTOR_LABEL[asset.sector]} · {ZONE_STEP[asset.zone]}
          </p>
        </div>
        <button
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="rounded-r1 p-1 text-ink3 hover:bg-hover hover:text-ink"
        >
          <Icon name="x" />
        </button>
      </div>
      <dl className="mt-4 grid grid-cols-3 gap-3 border-y border-line py-3">
        <div>
          <dt className="text-[12px] text-ink3">Chance of compromise</dt>
          <dd className="mt-0.5 text-[16px] font-semibold">
            <Num n={asset.P} format={fmtProb} />
          </dd>
        </div>
        <div>
          <dt className="text-[12px] text-ink3">Risk removed if secured</dt>
          <dd className="mt-0.5 text-[16px] font-semibold">
            <Num n={asset.G_share} format={(v) => fmtPct(v, 1)} />
          </dd>
        </div>
        <div>
          <dt className="text-[12px] text-ink3">Fix within</dt>
          <dd className="mt-0.5 text-[16px] font-semibold">{fmtUrgency(asset.urgency)}</dd>
        </div>
      </dl>
      <p className="mt-3 text-[13.5px] leading-relaxed text-ink2">
        {brief.data ? brief.data.summary : brief.isLoading ? 'Writing the brief…' : null}
      </p>
      <div className="mt-4 flex gap-2">
        <button
          type="button"
          onClick={() => onRun(asset.asset_id)}
          className="inline-flex h-9 flex-1 items-center justify-center gap-2 rounded-r2 bg-accent-bg text-[13.5px] font-semibold text-white hover:brightness-110"
        >
          <Icon name="play" />
          Simulate an attack
        </button>
        <button
          type="button"
          onClick={() => open(asset.asset_id)}
          className="inline-flex h-9 items-center rounded-r2 border border-line2 px-3 text-[13.5px] font-medium hover:bg-hover"
        >
          Full details
        </button>
      </div>
    </section>
  )
}

// ---- the simulation story -------------------------------------------------------------------------

function StepHead({
  n,
  title,
  state,
}: {
  n: number
  title: string
  state: 'todo' | 'active' | 'done'
}) {
  return (
    <div className="flex items-center gap-3">
      <span
        className={`flex h-6 w-6 flex-none items-center justify-center rounded-full text-[12px] font-semibold ${
          state === 'active'
            ? 'bg-crit text-white'
            : state === 'done'
              ? 'bg-surface2 text-ink2 ring-1 ring-line2'
              : 'bg-transparent text-ink3 ring-1 ring-line2'
        }`}
      >
        {n}
      </span>
      <h3 className={`text-[15px] font-semibold ${state === 'todo' ? 'text-ink3' : ''}`}>
        {title}
      </h3>
    </div>
  )
}

export interface Defence {
  action: ActionRef
  result: WhatIfOut
  segment: number | null
}

function Defend({
  sim,
  nameOf,
  onDefended,
  defence,
}: {
  sim: AttackSim
  nameOf: (id: string) => string
  onDefended: (d: Defence | null) => void
  defence: Defence | null
}) {
  const plan = usePlan(40)
  const whatif = useWhatIf()
  const { log } = useActivity()
  const recommended = useMemo(
    () => (plan.data ? planStepOnPath(plan.data.ours, sim.path) : null),
    [plan.data, sim.path],
  )
  const links = useMemo(() => {
    const hops = sim.path?.hops ?? []
    return hops.slice(1).map((h, i) => ({ src: hops[i].asset_id, dst: h.asset_id }))
  }, [sim.path])

  const apply = (action: ActionRef) => {
    whatif.mutate(
      { actions: [action] },
      {
        onSuccess: (result) => {
          onDefended({ action, result, segment: pathSegmentOf(action, sim.path) })
          log({
            kind: result.refusals.length ? 'refused' : 'whatif',
            title: describeAction(action, nameOf),
            detail: `Defending ${nameOf(sim.target ?? '')} in the attack simulation`,
            effect: result.delta_pct,
            effectFormat: 'pct',
            source: 'GRAPH',
            assetId: sim.target ?? undefined,
            status: result.refusals.length ? 'Refused' : 'Applied',
          })
        },
      },
    )
  }

  const targetChange = defence?.result.changed_assets.find((c) => c.asset_id === sim.target)
  const resultRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (defence) resultRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
  }, [defence])
  const applied = (a: ActionRef) =>
    defence?.action.id === a.id && defence.action.target === a.target

  return (
    <div className="mt-3 space-y-3 pl-9">
      {recommended ? (
        <div className="rounded-r2 border border-line2 bg-surface2 p-3.5">
          <p className="text-[12px] font-medium text-good">Recommended by the CityRisk plan</p>
          <p className="mt-1 text-[14px] font-medium leading-snug">
            {describeAction(recommended.action, nameOf)}
          </p>
          {applied(recommended.action) ? (
            <p className="mt-3 inline-flex items-center gap-2 text-[13.5px] font-semibold text-good">
              <Icon name="shield" />
              Applied
            </p>
          ) : (
            <button
              type="button"
              disabled={whatif.isPending}
              onClick={() => apply(recommended.action)}
              className="mt-3 inline-flex h-9 items-center gap-2 rounded-r2 bg-good px-4 text-[13.5px] font-semibold text-bg hover:brightness-110 disabled:opacity-60"
            >
              <Icon name="shield" />
              {whatif.isPending ? 'Working it out…' : 'Apply this fix'}
            </button>
          )}
        </div>
      ) : null}
      {links.length ? (
        <div>
          <p className="text-[12.5px] text-ink3">Or harden a link on the way in</p>
          <ul className="mt-1.5 space-y-1.5">
            {links.map((l) => (
              <li key={`${l.src}-${l.dst}`} className="flex items-center gap-2 text-[13px]">
                <span className="min-w-0 flex-1 truncate text-ink2">
                  {nameOf(l.src)} → {nameOf(l.dst)}
                </span>
                <button
                  type="button"
                  disabled={whatif.isPending}
                  onClick={() => apply({ id: 'enable_mfa', target: `${l.src}->${l.dst}` })}
                  className="rounded-r1 border border-line2 px-2 py-1 text-[12px] font-medium hover:bg-hover disabled:opacity-60"
                >
                  Require MFA
                </button>
                <button
                  type="button"
                  disabled={whatif.isPending}
                  onClick={() => apply({ id: 'segment', target: `${l.src}->${l.dst}` })}
                  className="rounded-r1 border border-line2 px-2 py-1 text-[12px] font-medium hover:bg-hover disabled:opacity-60"
                >
                  Firewall
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {whatif.isError ? (
        <p role="alert" className="text-[13px] text-crit">
          {describeError(whatif.error, 'The fix could not be evaluated')}
        </p>
      ) : null}
      {defence ? (
        <div
          ref={resultRef}

          className="rounded-r2 border border-good/40 bg-good/10 p-3.5"
          data-testid="defence-result"
        >
          {defence.result.refusals.length ? (
            <p className="text-[13.5px]">
              <span className="font-semibold">Refused: </span>
              {defence.result.refusals[0].reason}
            </p>
          ) : (
            <>
              <p className="text-[13.5px] font-semibold">
                {describeAction(defence.action, nameOf)}
              </p>
              <p className="mt-1.5 text-[13.5px] text-ink2">
                City risk falls by{' '}
                <span className="font-semibold text-ink">
                  <Num n={defence.result.delta_pct} format={(v) => fmtPct(Math.abs(v), 1)} />
                </span>
                , from <Num n={defence.result.before} format={fmtPhe} unit="PHE" /> to{' '}
                <Num n={defence.result.after} format={fmtPhe} unit="PHE" />.
              </p>
              {targetChange ? (
                <p className="mt-1 text-[13.5px] text-ink2">
                  Chance {nameOf(sim.target ?? '')} is compromised:{' '}
                  <Num n={targetChange.p_before} format={fmtProbFine} /> →{' '}
                  <span className="font-semibold text-ink">
                    <Num n={targetChange.p_after} format={fmtProbFine} />
                  </span>
                </p>
              ) : null}
            </>
          )}
          <button
            type="button"
            onClick={() => onDefended(null)}
            className="mt-2 text-[12.5px] font-medium text-accent hover:underline"
          >
            Undo
          </button>
        </div>
      ) : null}
    </div>
  )
}

function Story({
  sim,
  byId,
  defence,
  onDefended,
}: {
  sim: AttackSim
  byId: Map<string, AssetSummary>
  defence: Defence | null
  onDefended: (d: Defence | null) => void
}) {
  const nameOf = (id: string) => byId.get(id)?.name ?? id
  const target = sim.target ? byId.get(sim.target) : undefined
  const hops = sim.path?.hops ?? []
  const breakin = sim.phase === 'breakin' || sim.phase === 'loading'
  const outageOn = sim.phase === 'outage' || sim.phase === 'done'
  const step = sim.cascade?.steps[sim.step]
  const down = step?.down ?? []
  const groups = downBySector(down, (id) => byId.get(id)?.sector)
  const health = groups.find((g) => g.sector === 'health')?.ids.length ?? 0
  const detail = `Assets out of service at this step of the 24 h cascade from ${target?.name ?? 'the target'} (GET /api/cascade)`
  const defendRef = useRef<HTMLLIElement>(null)
  useEffect(() => {
    if (sim.phase === 'done')
      defendRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
  }, [sim.phase])

  return (
    <section data-testid="sim-story">
      <div className="flex items-start justify-between gap-3">
        <div>
          <Eyebrow>Attack simulation</Eyebrow>
          <h2 className="mt-1 text-[18px] font-semibold leading-snug">
            {target?.name ?? 'Loading…'}
          </h2>
        </div>
        <button
          type="button"
          onClick={sim.reset}
          className="rounded-r2 border border-line2 px-3 py-1.5 text-[12.5px] font-medium hover:bg-hover"
        >
          End
        </button>
      </div>

      {sim.error ? (
        <p role="alert" className="mt-4 text-[13.5px] text-crit">
          The simulation data could not be loaded. Check that the API is running.
        </p>
      ) : null}

      <ol className="mt-5 space-y-6">
        <li>
          <StepHead n={1} title="Break-in" state={breakin ? 'active' : 'done'} />
          {hops.length === 0 && !breakin ? (
            <p className="mt-2 pl-9 text-[13.5px] text-ink2">
              No route from the internet reaches this asset. The outage below shows what happens if
              it fails anyway, for example through an insider.
            </p>
          ) : (
            <ol className="mt-3 space-y-2.5 pl-9">
              {hops.map((h, i) => {
                const shown = i < sim.revealed || !breakin
                const a = byId.get(h.asset_id)
                return (
                  <li
                    key={h.asset_id}
                    className={`relative transition-opacity duration-500 ${shown ? 'opacity-100' : 'opacity-25'}`}
                  >
                    <div className="flex items-baseline gap-2">
                      <span
                        className={`text-[12px] font-semibold ${shown ? 'text-crit' : 'text-ink3'}`}
                      >
                        {i + 1}
                      </span>
                      <span className="text-[13.5px] font-medium">
                        {h.name ?? a?.name ?? h.asset_id}
                      </span>
                      <span className="text-[12px] text-ink3">{a ? ZONE_STEP[a.zone] : ''}</span>
                    </div>
                    {shown ? (
                      <p className="mt-0.5 pl-4 text-[12.5px] leading-snug text-ink2">
                        {h.techniques.map((t) => t.name).join(' · ')}
                      </p>
                    ) : null}
                  </li>
                )
              })}
              {sim.path && !breakin ? (
                <li className="pl-4 text-[12.5px] text-ink3">
                  Chance this exact route succeeds: <Num n={sim.path.prob} format={fmtProbFine} />
                </li>
              ) : null}
            </ol>
          )}
        </li>

        <li>
          <StepHead
            n={2}
            title="Outage spreads for 24 hours"
            state={outageOn ? (sim.phase === 'done' ? 'done' : 'active') : 'todo'}
          />
          {outageOn && sim.cascade ? (
            <div className="mt-3 pl-9">
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-r2 border border-line2 bg-surface2 p-3">
                  <p className="text-[12px] text-ink3">Assets out of service</p>
                  <p className="mt-0.5 text-[24px] font-semibold leading-none text-warn">
                    <Num n={countNum(down.length, detail)} format={fmtCount} />
                  </p>
                </div>
                <div className="rounded-r2 border border-line2 bg-surface2 p-3">
                  <p className="text-[12px] text-ink3">Hospitals affected</p>
                  <p
                    className={`mt-0.5 text-[24px] font-semibold leading-none ${health ? 'text-crit' : ''}`}
                  >
                    <Num n={countNum(health, detail)} format={fmtCount} />
                  </p>
                </div>
              </div>
              <ul className="mt-3 flex flex-wrap gap-1.5">
                {groups.map((g) => (
                  <li
                    key={g.sector}
                    className="inline-flex items-center gap-1.5 rounded-full border border-line2 px-2.5 py-1 text-[12px] text-ink2"
                  >
                    <Glyph sector={g.sector} className="h-3 w-3" />
                    {SECTOR_LABEL[g.sector]} {g.ids.length}
                  </li>
                ))}
              </ul>
              {sim.phase === 'done' ? (
                <p className="mt-3 text-[13.5px] text-ink2">
                  Expected loss if this attack succeeds:{' '}
                  <span className="font-semibold text-ink">
                    <Num n={sim.cascade.impact} format={fmtPhe} unit="person-hours" />
                  </span>
                </p>
              ) : step ? (
                <p className="mt-3 text-[12.5px] text-ink3">
                  <Num n={step.t} format={fmtClock} /> after the break-in
                </p>
              ) : null}
            </div>
          ) : null}
        </li>

        <li ref={defendRef}>
          <StepHead n={3} title="Defend" state={sim.phase === 'done' ? 'active' : 'todo'} />
          {sim.phase === 'done' ? (
            <Defend sim={sim} nameOf={nameOf} onDefended={onDefended} defence={defence} />
          ) : null}
        </li>
      </ol>
    </section>
  )
}

export function SimPanel({
  sim,
  assets,
  byId,
  selected,
  onSelect,
  defaultTarget,
  defence,
  onDefended,
}: {
  sim: AttackSim
  assets: AssetSummary[]
  byId: Map<string, AssetSummary>
  selected: string | null
  onSelect: (id: string | null) => void
  defaultTarget: string | null
  defence: Defence | null
  onDefended: (d: Defence | null) => void
}) {
  const { log } = useActivity()
  const run = (id: string) => {
    onSelect(null)
    onDefended(null)
    sim.start(id)
  }
  // Record a finished simulation in the activity log once.
  const finished = sim.phase === 'done' && sim.cascade
  useEffect(() => {
    if (!finished || !sim.cascade || !sim.target) return
    const last = sim.cascade.steps[sim.cascade.steps.length - 1]
    log({
      kind: 'replay',
      title: `Attack simulated on ${byId.get(sim.target)?.name ?? sim.target}`,
      detail: `${last?.down.length ?? 0} assets out of service within 24 h`,
      effect: sim.cascade.impact,
      effectFormat: 'phe',
      source: 'GRAPH',
      assetId: sim.target,
      status: 'Done',
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per finished run
  }, [finished])

  const sel = selected ? byId.get(selected) : undefined
  return (
    <aside
      className="h-full overflow-y-auto border-l border-line bg-bg p-5"
      aria-label="Simulation and details"
    >
      {sim.phase !== 'idle' ? (
        <Story sim={sim} byId={byId} defence={defence} onDefended={onDefended} />
      ) : (
        <>
          {sel ? (
            <AssetCard asset={sel} onClose={() => onSelect(null)} onRun={run} />
          ) : (
            <Launcher assets={assets} onRun={run} defaultTarget={defaultTarget} />
          )}
          <TopRisks assets={assets} onPick={(id) => onSelect(id)} />
        </>
      )}
    </aside>
  )
}
