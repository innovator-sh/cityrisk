import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, describeError } from '../api/client'
import { useAsset, useAssets, useCascade, useExplain, useTwin, useWhatIf } from '../api/hooks'
import type { ActionRef, AssetDetail, Num as ApiNum, WhatIfOut } from '../api/types'
import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import {
  ACTION_LABEL,
  fmtCvss,
  fmtDriver,
  fmtHours,
  fmtPct,
  fmtPhe,
  fmtProb,
  fmtUrgency,
  SECTOR_LABEL,
  WEAKNESS_LABEL,
  ZONE_LABEL,
} from '../format'
import { useActivity } from '../state/activity'
import { useSelection, type SheetTab } from '../state/selection'
import { Compliance } from './Compliance'

const TABS: { id: SheetTab; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'vulns', label: 'Flaws' },
  { id: 'paths', label: 'Paths' },
  { id: 'cascade', label: 'Impact' },
  { id: 'why', label: 'Why' },
  { id: 'fixes', label: 'Fixes' },
  { id: 'compliance', label: 'Compliance' },
]

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-line py-2.5">
      <dt className="text-[13.5px] text-ink2">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  )
}

const pctFmt = (v: number) => fmtPct(v, 1)

function Brief({ id }: { id: string }) {
  const ex = useExplain(id)
  if (ex.isLoading) return <p className="text-ink2">Writing the brief…</p>
  if (!ex.data) return null
  const g = ex.data.grounding
  return (
    <section data-testid="brief">
      <p className="text-[15.5px] leading-relaxed">{ex.data.summary}</p>
      <ul className="mt-3 space-y-1.5 text-[14px] text-ink2">
        {ex.data.why.map((s) => (
          <li key={s} className="flex gap-2">
            <span className="mt-[9px] h-1 w-1 flex-none rounded-full bg-ink3" aria-hidden />
            <span>{s}</span>
          </li>
        ))}
      </ul>
      <div className="mt-4 rounded-r2 border border-good/40 bg-good/10 p-3.5 text-[14px]">
        <p className="text-[12px] font-semibold uppercase tracking-[0.06em] text-good">
          What to do
        </p>
        <p className="mt-1">{ex.data.fix}</p>
      </div>
      <p className="mt-2 text-[12px] text-ink2">
        {g.template_used ? 'Written from the engine’s results' : 'Written by the language model'};
        every number is checked against the engine
        {g.stripped ? ` (${g.stripped} sentence removed)` : ''}.
      </p>
    </section>
  )
}

function Overview({ a }: { a: AssetDetail }) {
  return (
    <div>
      <Brief id={a.asset_id} />
      <dl className="mt-5">
        <Row label="City risk removed if secured">
          <Num n={a.G_share} format={pctFmt} />
        </Row>
        <Row label="Chance it is compromised">
          <Num n={a.P} format={fmtProb} />
        </Row>
        <Row label="Fix within">{fmtUrgency(a.urgency)}</Row>
        <Row label="Confidence">{a.confidence}</Row>
        <Row label="Main driver">{fmtDriver(a.top_driver)}</Row>
        <Row label="Where it sits">
          {SECTOR_LABEL[a.sector]}, {ZONE_LABEL[a.zone]}
        </Row>
        <Row label="Weaknesses">
          {a.record.weaknesses.length
            ? a.record.weaknesses.map((w) => WEAKNESS_LABEL[w]).join(', ')
            : 'None found'}
        </Row>
        <Row label="Patchable">{a.record.patchable ? 'Yes' : 'No, it is an OT device'}</Row>
      </dl>
    </div>
  )
}

function Vulns({ a }: { a: AssetDetail }) {
  if (!a.vulns.length)
    return <p className="text-ink2">No known flaws for this asset in the cached feeds.</p>
  return (
    <table className="w-full border-collapse text-[13.5px]">
      <thead>
        <tr className="border-b border-line2 text-left text-ink2">
          <th className="pb-2 font-normal">Flaw</th>
          <th className="pb-2 text-right font-normal">CVSS</th>
          <th className="pb-2 text-right font-normal">Exploit chance</th>
          <th className="pb-2 pl-3 font-normal">Listed as exploited</th>
        </tr>
      </thead>
      <tbody>
        {a.vulns.map((v) => (
          <tr key={v.cve_id} className="border-b border-line align-top">
            <td className="py-2.5 pr-2">
              {v.cve_id}
              <div className="text-ink2">
                Fix: {v.fix_type === 'none' ? 'none known' : v.fix_type}
              </div>
            </td>
            <td className="py-2.5 text-right">
              <Num n={v.cvss} format={fmtCvss} />
            </td>
            <td className="py-2.5 text-right">
              {v.epss ? (
                <Num n={v.epss} format={fmtProb} />
              ) : (
                <span className="text-ink2">None</span>
              )}
            </td>
            <td className="py-2.5 pl-3">
              {v.in_kev
                ? `Yes, ${v.kev_date_added ?? ''}${v.kev_ransomware === 'Known' ? ', ransomware' : ''}`
                : 'No'}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Paths({ a }: { a: AssetDetail }) {
  if (!a.paths.length)
    return <p className="text-ink2">No modelled attack path reaches this asset.</p>
  return (
    <div className="space-y-6">
      {a.paths.map((p, i) => (
        <div key={i}>
          <div className="mb-3 text-[13.5px] text-ink2">
            Path {i + 1}, likelihood <Num n={p.prob} format={fmtProb} />
          </div>
          <ol className="relative ml-3 border-l border-line2 pl-6">
            {p.hops.map((h, j) => (
              <li key={`${h.asset_id}-${j}`} className="relative pb-5 last:pb-0">
                <span className="absolute -left-[31px] top-0.5 grid h-5 w-5 place-items-center rounded-full border border-line2 bg-surface text-[11px] text-ink2">
                  {j + 1}
                </span>
                <div className="font-medium">{h.name ?? h.asset_id}</div>
                <div className="text-[13px] text-ink2">
                  {j > 0 ? (
                    <>
                      Link success <Num n={h.f_in} format={fmtProb} />,{' '}
                    </>
                  ) : null}
                  technique {h.attack_ids.join(', ') || 'none listed'}
                </div>
              </li>
            ))}
          </ol>
        </div>
      ))}
    </div>
  )
}

function Cascade({ id }: { id: string }) {
  const cascade = useCascade(id)
  const assets = useAssets()
  const [k, setK] = useState(24)
  const names = useMemo(
    () => new Map((assets.data ?? []).map((x) => [x.asset_id, x.name])),
    [assets.data],
  )
  if (cascade.isLoading) return <p className="text-ink2">Loading the cascade…</p>
  if (!cascade.data) return <p className="text-ink2">No cascade is available.</p>
  const steps = cascade.data.steps
  const step = steps[Math.min(k, steps.length - 1)]
  const worst = [...cascade.data.hours_lost]
    .sort((a, b) => b.hours.value - a.hours.value)
    .slice(0, 8)
  return (
    <div>
      <p className="text-[15px]">
        If this asset is taken over, expected loss is{' '}
        <Num n={cascade.data.impact} format={fmtPhe} unit="PHE" />.
      </p>
      <div className="mt-4 flex items-center gap-3 text-[13.5px]">
        <label htmlFor="sheet-hours" className="text-ink2">
          Hours after
        </label>
        <input
          id="sheet-hours"
          type="range"
          min={0}
          max={steps.length - 1}
          value={k}
          onChange={(e) => setK(Number(e.target.value))}
          className="flex-1 accent-accent"
        />
        <Num n={step.t} format={fmtHours} />
      </div>
      <p className="mt-2 text-[14px] text-ink2" aria-live="polite">
        {step.down.length} assets are down at this point.
      </p>
      <h4 className="mb-2 mt-5 text-[13px] text-ink2">Down for longest</h4>
      <ul>
        {worst.map((h) => (
          <li
            key={h.asset_id}
            className="flex items-baseline justify-between border-b border-line py-2 text-[14px]"
          >
            <span>{names.get(h.asset_id) ?? h.asset_id}</span>
            <Num n={h.hours} format={fmtHours} />
          </li>
        ))}
      </ul>
    </div>
  )
}

function Bar({
  value,
  max,
  tone = 'accent',
}: {
  value: number
  max: number
  tone?: 'accent' | 'risk'
}) {
  const width = max > 0 ? Math.max(1, Math.min(100, (value / max) * 100)) : 0
  return (
    <span className="block h-1.5 w-full overflow-hidden rounded-full bg-line" aria-hidden>
      <span
        className={`block h-full rounded-full ${tone === 'risk' ? 'bg-risk' : 'bg-accent'}`}
        style={{ width: `${width}%` }}
      />
    </span>
  )
}

/** "Why is this asset high risk?": the likelihood trace as a waterfall, ending at the chance. */
function Why({ a }: { a: AssetDetail }) {
  const w = a.why
  const rows: { label: string; n: ApiNum; note?: string }[] = [
    { label: 'Flaw likelihood', n: w.vuln_p, note: `${w.contributions.length} flaws combined` },
    {
      label: 'Weakness floor',
      n: w.weakness_floor,
      note: w.floor_weakness ? WEAKNESS_LABEL[w.floor_weakness] : 'No weakness sets a floor',
    },
    { label: 'Security software factor', n: w.edr_factor },
    { label: 'Local chance', n: w.p_local, note: 'Before any attacker has to get there' },
    { label: 'Entry weight', n: w.entry_weight, note: 'How exposed the asset is to start from' },
    { label: 'Reach through other assets', n: w.reach },
    { label: 'Chance it is compromised', n: a.P, note: 'Local chance times reach' },
  ]
  const sectors = w.impact_by_sector
  const maxLoss = Math.max(0, ...sectors.map((s) => s.impact.value))
  return (
    <div>
      <ul>
        {rows.map((r) => (
          <li key={r.label} className="border-b border-line py-2.5">
            <div className="flex items-baseline justify-between gap-4">
              <span className="text-[14px]">{r.label}</span>
              <Num n={r.n} format={fmtProb} />
            </div>
            <Bar value={r.n.value} max={1} />
            {r.note ? <div className="mt-1 text-[12.5px] text-ink2">{r.note}</div> : null}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-[12.5px] text-ink2">
        Assets are ranked by the city risk removed if secured, not by their own chance.
      </p>
      <h4 className="mb-2 mt-6 text-[13px] text-ink2">Where the loss lands if this asset falls</h4>
      {sectors.length === 0 ? (
        <p className="text-[14px] text-ink2">
          No other service stops if only this asset falls. Its risk comes from what it lets an
          attacker reach.
        </p>
      ) : (
        <ul>
          {sectors.map((s) => (
            <li key={s.sector} className="py-1.5">
              <div className="flex items-baseline justify-between text-[14px]">
                <span>{SECTOR_LABEL[s.sector]}</span>
                <Num n={s.impact} format={fmtPhe} unit="PHE" />
              </div>
              <Bar value={s.impact.value} max={maxLoss} tone="risk" />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * Failover twin (P9, defects.md D-901): an isolated standby that takes over when this asset is
 * compromised. A what-if outside the planner; its restore time and effort are assumptions
 * (config/twin.json), and the card says so. Numbers come from POST /api/twin and are never
 * derived here.
 */
function TwinCard({ a }: { a: AssetDetail }) {
  const twin = useTwin()
  const { log } = useActivity()
  const r = twin.data
  const current = r && r.asset_id === a.asset_id ? r : null

  function run() {
    twin.mutate(a.asset_id, {
      onSuccess: (res) =>
        log({
          kind: 'whatif',
          title: `Failover twin: ${a.name}`,
          effect: res.delta_pct,
          effectFormat: 'pct',
          source: 'GRAPH',
          assetId: a.asset_id,
          status: 'Applied',
        }),
    })
  }

  return (
    <div className="mb-4 rounded-r2 border border-line p-3 text-[13.5px]" data-testid="twin-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="font-medium">Failover twin</div>
          <p className="mt-0.5 text-ink3">
            An isolated standby takes over if this asset is compromised. A modelled replica, not a
            real clone.
          </p>
        </div>
        <button
          type="button"
          onClick={run}
          disabled={twin.isPending}
          className="shrink-0 rounded-r2 border border-line2 px-3 py-1.5 text-ink hover:bg-hover disabled:opacity-40"
        >
          {twin.isPending ? 'Running…' : 'Run twin'}
        </button>
      </div>
      {twin.isError ? (
        <p role="alert" className="mt-2 text-risk">
          {describeError(twin.error, 'The twin could not be calculated')}
        </p>
      ) : null}
      {current ? (
        <div className="mt-3" aria-live="polite">
          {current.applies ? (
            <>
              <div>
                Down for <Num n={current.restore_hours_before} format={fmtHours} /> →{' '}
                <Num n={current.restore_hours_after} format={fmtHours} /> after a compromise.
              </div>
              <div className="mt-1">
                City risk <Num n={current.before} format={fmtPhe} unit="PHE" /> →{' '}
                <Num n={current.after} format={fmtPhe} unit="PHE" />{' '}
                <span className="font-medium text-good">
                  <Num n={current.delta_pct} format={(v) => fmtPct(v, 1, true)} />
                </span>
              </div>
              <div className="mt-1 text-ink3">
                About <Num n={current.effort_hours} format={fmtHours} /> of work to set up.
              </div>
            </>
          ) : (
            <p className="text-ink3">
              This asset already restores within the twin's failover time (
              <Num n={current.restore_hours_after} format={fmtHours} />
              ), so a twin adds nothing here.
            </p>
          )}
        </div>
      ) : null}
    </div>
  )
}

/** How many candidate fixes "Compare" runs. Each is one /whatif call (about 0.1 s). */
const COMPARE_MAX = 12

interface Candidate {
  action: ActionRef
  effort: ApiNum
  refused: string | null
}

const keyOf = (r: ActionRef) => `${r.id}|${r.target}`
const targetLabel = (t: string) => t.replace('->', ' → ')

/**
 * Candidate fixes for this asset come from P4's `controls` (actions that would change something,
 * with the OT-rule refusal for targets that are not allowed). The effect of each fix is one
 * /whatif call, so it is fetched when you ask: on one row, or "Compare" for the first few.
 */
function Fixes({ a }: { a: AssetDetail }) {
  const whatif = useWhatIf()
  const { log } = useActivity()
  const [picked, setPicked] = useState<ActionRef | null>(null)
  const [compared, setCompared] = useState<Record<string, WhatIfOut>>({})
  const [comparing, setComparing] = useState(false)
  const [compareError, setCompareError] = useState<string | null>(null)

  const candidates: Candidate[] = a.controls.flatMap((c) =>
    c.targets.map((t) => ({
      action: { id: c.action_id, target: t.target },
      effort: c.effort_hours,
      refused: t.refused,
    })),
  )
  const allowed = candidates.filter((c) => !c.refused)
  const blocked = candidates.filter((c) => c.refused)
  const sorted = [...allowed].sort(
    (x, y) =>
      (compared[keyOf(x.action)]?.delta_pct.value ?? Infinity) -
      (compared[keyOf(y.action)]?.delta_pct.value ?? Infinity),
  )

  function apply(action: ActionRef) {
    setPicked(action)
    whatif.mutate(
      { actions: [action] },
      {
        onSuccess: (r) =>
          log({
            kind: r.refusals.length ? 'refused' : 'whatif',
            title: `${r.refusals.length ? 'Refused' : 'What-if'}: ${ACTION_LABEL[action.id]}`,
            detail: r.refusals[0]?.reason,
            effect: r.delta_pct,
            effectFormat: 'pct',
            source: 'GRAPH',
            assetId: a.asset_id,
            status: r.refusals.length ? 'Refused' : 'Applied',
          }),
      },
    )
  }

  async function compare() {
    setComparing(true)
    setCompareError(null)
    try {
      for (const c of allowed.slice(0, COMPARE_MAX)) {
        const r = await api.whatif({ actions: [c.action] })
        setCompared((prev) => ({ ...prev, [keyOf(c.action)]: r }))
      }
    } catch (err) {
      setCompareError(describeError(err, 'The comparison stopped'))
    } finally {
      setComparing(false)
    }
  }

  const res = whatif.data
  return (
    <div>
      <TwinCard a={a} />
      {allowed.length > 0 ? (
        <div className="mb-3 flex items-center justify-between gap-3 text-[13.5px] text-ink2">
          <span>
            {allowed.length} fixes apply here.
            {allowed.length > COMPARE_MAX ? ` Compare checks the first ${COMPARE_MAX}.` : ''}
          </span>
          <button
            type="button"
            onClick={() => void compare()}
            disabled={comparing}
            className="rounded-r2 border border-line2 px-3 py-1.5 text-ink hover:bg-hover disabled:opacity-40"
          >
            {comparing ? 'Comparing…' : 'Compare fixes'}
          </button>
        </div>
      ) : null}
      {compareError ? (
        <p role="alert" className="mb-3 text-[13.5px] text-risk">
          {compareError}
        </p>
      ) : null}
      {sorted.length ? (
        <ul>
          {sorted.map((c) => {
            const done = compared[keyOf(c.action)]
            return (
              <li key={keyOf(c.action)}>
                <button
                  type="button"
                  onClick={() => apply(c.action)}
                  aria-pressed={picked !== null && keyOf(picked) === keyOf(c.action)}
                  className="flex w-full items-center justify-between gap-3 rounded-r2 px-3 py-3 text-left hover:bg-hover aria-pressed:bg-hover"
                >
                  <span>
                    <span className="block font-medium">{ACTION_LABEL[c.action.id]}</span>
                    <span className="text-[13px] text-ink2">
                      {targetLabel(c.action.target)}, <Num n={c.effort} format={fmtHours} /> of work
                    </span>
                  </span>
                  {done ? (
                    <span className={done.delta_pct.value < 0 ? 'text-good' : 'text-ink2'}>
                      <Num n={done.delta_pct} format={(v) => fmtPct(v, 1)} />
                    </span>
                  ) : null}
                </button>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="text-ink2">No fix can be applied to this asset directly.</p>
      )}
      {blocked.length ? (
        <div className="mt-5 rounded-r2 bg-surface2 p-3 text-[13.5px]">
          <p className="text-ink2">Not allowed for this asset</p>
          <ul className="mt-1">
            {blocked.map((c) => (
              <li key={keyOf(c.action)} className="flex items-start justify-between gap-3 py-1.5">
                <span>
                  {ACTION_LABEL[c.action.id]}, {targetLabel(c.action.target)}
                  <span className="block text-warn">{c.refused}</span>
                </span>
                <button
                  type="button"
                  onClick={() => apply(c.action)}
                  className="shrink-0 rounded-full border border-line2 px-3 py-1 hover:bg-hover"
                >
                  See alternatives
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {whatif.isPending ? (
        <div className="mt-4 h-16 animate-pulse rounded-r2 bg-line" aria-label="Calculating" />
      ) : null}
      {whatif.isError ? (
        <p role="alert" className="mt-4 text-[13.5px] text-risk">
          {describeError(whatif.error, 'The what-if could not be calculated')}
        </p>
      ) : null}
      {res ? (
        <div className="mt-4 rounded-r2 bg-surface2 p-4 text-[14px]" aria-live="polite">
          City risk <Num n={res.before} format={fmtPhe} unit="PHE" /> →{' '}
          <Num n={res.after} format={fmtPhe} unit="PHE" />{' '}
          <span className="font-medium text-good">
            <Num n={res.delta_pct} format={(v) => fmtPct(v, 1, true)} />
          </span>
          {res.refusals.map((r) => (
            <div key={keyOf(r.action)} className="mt-3">
              <p className="text-warn">{r.reason}</p>
              {r.alternatives.length ? <p className="mt-1 text-ink2">Try instead:</p> : null}
              <div className="mt-1 flex flex-wrap gap-2">
                {r.alternatives.map((alt) => (
                  <button
                    key={keyOf(alt)}
                    type="button"
                    onClick={() => apply(alt)}
                    className="rounded-full border border-line2 px-3 py-1 hover:bg-hover"
                  >
                    {ACTION_LABEL[alt.id]}, {targetLabel(alt.target)}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}

/** Detail drawer for one asset. It opens on demand from any map point, graph node or table row. */
export function AssetSheet() {
  const { assetId, tab, setTab, close } = useSelection()
  const asset = useAsset(assetId)
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!assetId) return
    closeRef.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [assetId, close])

  if (!assetId) return null
  const a = asset.data
  return (
    <>
      <div className="fixed inset-0 z-[70] bg-scrim" onClick={close} aria-hidden />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={a ? `${a.name} details` : 'Asset details'}
        className="fixed inset-y-0 right-0 z-[80] flex w-[520px] max-w-full flex-col border-l border-line2 bg-surface shadow-2xl"
      >
        <header className="px-6 pt-6">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="text-xl font-semibold leading-tight tracking-tight">
                {a?.name ?? 'Loading…'}
              </h2>
              {a ? (
                <p className="mt-0.5 text-[13.5px] text-ink2">
                  {SECTOR_LABEL[a.sector]} · {ZONE_LABEL[a.zone]}
                </p>
              ) : null}
            </div>
            <button
              ref={closeRef}
              type="button"
              onClick={close}
              aria-label="Close"
              className="grid h-8 w-8 place-items-center rounded-r1 text-ink2 hover:bg-hover hover:text-ink"
            >
              <Icon name="x" />
            </button>
          </div>
          <div
            role="tablist"
            aria-label="Asset details"
            className="mt-4 flex gap-5 overflow-x-auto border-b border-line"
          >
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={tab === t.id || (t.id === 'overview' && tab === 'explain')}
                onClick={() => setTab(t.id)}
                className={`relative h-10 shrink-0 text-[14px] ${tab === t.id || (t.id === 'overview' && tab === 'explain') ? 'font-medium text-ink' : 'text-ink2 hover:text-ink'}`}
              >
                {t.label}
                {tab === t.id || (t.id === 'overview' && tab === 'explain') ? (
                  <span className="absolute inset-x-0 -bottom-px h-0.5 bg-accent" />
                ) : null}
              </button>
            ))}
          </div>
        </header>
        <div className="flex-1 overflow-y-auto p-6">
          {asset.isLoading ? <p className="text-ink2">Loading…</p> : null}
          {asset.isError ? (
            <p role="alert" className="text-risk">
              This asset could not be loaded. Check that the API is running.
            </p>
          ) : null}
          {a && (tab === 'overview' || tab === 'explain') ? <Overview a={a} /> : null}
          {a && tab === 'vulns' ? <Vulns a={a} /> : null}
          {a && tab === 'paths' ? <Paths a={a} /> : null}
          {a && tab === 'cascade' ? <Cascade id={a.asset_id} /> : null}
          {a && tab === 'why' ? <Why a={a} /> : null}
          {a && tab === 'fixes' ? <Fixes a={a} /> : null}
          {a && tab === 'compliance' ? <Compliance id={a.asset_id} /> : null}
        </div>
      </aside>
    </>
  )
}
