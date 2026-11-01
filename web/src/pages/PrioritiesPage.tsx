import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useAssets, usePlan } from '../api/hooks'
import type { AssetSummary, Num as ApiNum, PlanStep } from '../api/types'
import { Glyph } from '../city/SimPanel'
import { describeAction } from '../city/story'
import { Num } from '../components/Num'
import { fmtHours, fmtPhe, SECTOR_LABEL } from '../format'
import { FixFirst } from '../panels/FixFirst'
import { PlanChart } from '../panels/PlanChart'
import { TryFix } from '../panels/TryFix'
import { useSelection } from '../state/selection'
import { clearHashParams, useHashParams } from '../useHashParams'

export function PageHeader({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string
  title: string
  children?: ReactNode
}) {
  return (
    <header className="mb-8">
      <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-accent">{eyebrow}</p>
      <h1 className="mt-2 max-w-[30ch] text-[30px] font-semibold leading-[1.15] tracking-tight">
        {title}
      </h1>
      {children ? (
        <p className="mt-3 max-w-[72ch] text-[15.5px] leading-relaxed text-ink2">{children}</p>
      ) : null}
    </header>
  )
}

export function Card({
  title,
  subtitle,
  children,
  id,
  aside,
}: {
  title: string
  subtitle?: string
  children: ReactNode
  id?: string
  aside?: ReactNode
}) {
  return (
    <section id={id} className="mb-6 scroll-mt-6 rounded-r3 border border-line bg-surface p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-[19px] font-semibold tracking-tight">{title}</h2>
          {subtitle ? (
            <p className="mt-1 max-w-[76ch] text-[14.5px] text-ink2">{subtitle}</p>
          ) : null}
        </div>
        {aside}
      </div>
      <div className="mt-5">{children}</div>
    </section>
  )
}

/** Three bars on one scale: risk today, after patching by CVSS, after the CityRisk plan. */
function Strategies() {
  const plan = usePlan(40)
  const p = plan.data
  if (!p)
    return (
      <p className="text-ink2">
        {plan.isLoading ? 'Working out the plan…' : 'The plan is not available.'}
      </p>
    )
  const oursEnd = p.ours_curve[p.ours_curve.length - 1]?.city_risk
  const baseEnd = p.baseline_curve[p.baseline_curve.length - 1]?.city_risk
  const rows: { label: string; note: string; n: ApiNum | undefined; tone: string }[] = [
    { label: 'Today', note: 'before any work', n: p.before, tone: 'bg-ink3' },
    { label: 'Patching by CVSS score', note: 'highest score first', n: baseEnd, tone: 'bg-warn' },
    {
      label: 'CityRisk plan',
      note: 'most risk removed per hour first',
      n: oursEnd,
      tone: 'bg-accent',
    },
  ]
  return (
    <div className="space-y-4" data-testid="plan-outcome">
      {rows.map((r) => {
        // Bar length: the value against today's, read from the API's own numbers (no new quantity).
        const share = r.n ? Math.max(0.006, r.n.value / p.before.value) : 0
        return (
          <div
            key={r.label}
            className="grid grid-cols-[230px_minmax(0,1fr)_150px] items-center gap-4"
          >
            <div>
              <p className="text-[15px] font-semibold">{r.label}</p>
              <p className="text-[13px] text-ink2">{r.note}</p>
            </div>
            <div className="h-7 overflow-hidden rounded-r1 bg-surface2">
              <div className={`h-full rounded-r1 ${r.tone}`} style={{ width: `${share * 100}%` }} />
            </div>
            <p className="text-right text-[20px] font-semibold">
              {r.n ? <Num n={r.n} format={fmtPhe} unit="PHE" /> : '…'}
            </p>
          </div>
        )
      })}
      <p className="text-[14px] text-ink2">
        Same team, same <Num n={p.budget_hours} format={fmtHours} /> of work. Only the order of the
        work changes, and with it how much of the city stays at risk.
      </p>
    </div>
  )
}

function StepRow({
  s,
  byId,
  before,
}: {
  s: PlanStep
  byId: Map<string, AssetSummary>
  before: ApiNum
}) {
  const { open } = useSelection()
  const nameOf = (id: string) => byId.get(id)?.name ?? id
  const assetId = s.action.target.includes('->')
    ? s.action.target.split('->')[1]
    : s.action.target.split(':')[0]
  const asset = byId.get(assetId)
  const left = Math.max(0.004, s.city_risk_after.value / before.value)
  return (
    <li className="grid grid-cols-[36px_minmax(0,1fr)_84px_130px_170px] items-center gap-4 border-b border-line py-3.5 last:border-0">
      <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent/15 text-[14px] font-semibold text-accent">
        {s.rank}
      </span>
      <div className="min-w-0">
        <button
          type="button"
          onClick={() => open(assetId, 'fixes')}
          className="text-left text-[15px] font-semibold text-ink hover:text-accent"
        >
          {describeAction(s.action, nameOf)}
        </button>
        <p className="mt-0.5 flex items-center gap-1.5 text-[13px] text-ink2">
          {asset ? <Glyph sector={asset.sector} className="h-3.5 w-3.5" /> : null}
          {asset ? SECTOR_LABEL[asset.sector] : null}
          {s.compensating_for.length ? (
            <span className="ml-1 rounded-full bg-warn/15 px-2 py-0.5 text-[12px] font-semibold text-warn">
              Instead of a patch the OT rule refuses
            </span>
          ) : null}
        </p>
      </div>
      <p className="text-right text-[15px] font-medium">
        <Num n={s.effort_hours} format={fmtHours} />
      </p>
      <p className="text-right text-[15px] font-semibold text-good">
        <Num n={s.delta} format={(v) => `−${fmtPhe(Math.abs(v))}`} unit="PHE" />
      </p>
      <div>
        <p className="text-right text-[14px]">
          <Num n={s.city_risk_after} format={fmtPhe} unit="PHE left" />
        </p>
        <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface2">
          <div className="h-full rounded-full bg-risk" style={{ width: `${left * 100}%` }} />
        </div>
      </div>
    </li>
  )
}

/** The CityRisk plan as a work order: what to do, in order, with hours and risk removed. */
function WorkPlan() {
  const plan = usePlan(40)
  const assets = useAssets()
  const [all, setAll] = useState(false)
  const byId = useMemo(
    () => new Map((assets.data ?? []).map((a) => [a.asset_id, a])),
    [assets.data],
  )
  const p = plan.data
  if (!p)
    return (
      <p className="text-ink2">
        {plan.isLoading ? 'Working out the plan…' : 'The plan is not available.'}
      </p>
    )
  const steps = all ? p.ours : p.ours.slice(0, 6)
  return (
    <div data-testid="work-plan">
      <div className="grid grid-cols-[36px_minmax(0,1fr)_84px_130px_170px] gap-4 border-b border-line2 pb-2 text-[13px] font-semibold text-ink2">
        <span>Step</span>
        <span>Do this</span>
        <span className="text-right">Work</span>
        <span className="text-right">Removes</span>
        <span className="text-right">City risk after</span>
      </div>
      <ol>
        {steps.map((s) => (
          <StepRow
            key={`${s.rank}-${s.action.id}-${s.action.target}`}
            s={s}
            byId={byId}
            before={p.before}
          />
        ))}
      </ol>
      {p.ours.length > 6 ? (
        <button
          type="button"
          onClick={() => setAll((v) => !v)}
          className="mt-3 text-[14px] font-semibold text-accent hover:underline"
        >
          {all ? 'Show the first six steps' : `Show all ${p.ours.length} steps`}
        </button>
      ) : null}
    </div>
  )
}

/** What to fix first: two strategies compared, the plan as a work order, the ranking, a what-if. */
export function PrioritiesPage() {
  const params = useHashParams()
  useEffect(() => {
    if (params.get('focus') !== 'try') return
    const t = setTimeout(() => {
      document.getElementById('try')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
      clearHashParams()
    }, 400)
    return () => clearTimeout(t)
  }, [params])
  return (
    <>
      <PageHeader
        eyebrow="Priorities"
        title="Fix what protects the city most, not what scores highest"
      >
        Every fix is scored by how much city-wide risk it removes for each hour of work. Here is the
        plan that follows from that, against the usual approach of patching the highest CVSS scores
        first.
      </PageHeader>
      <Card
        title="Same 40 hours, two strategies"
        subtitle="Expected loss of essential services left after the work, in person-hours (PHE)."
      >
        <Strategies />
      </Card>
      <Card
        title="The work plan"
        subtitle="Do these in order. Each step is the fix that removes the most risk per hour, given the ones before it. Select a step to see the asset’s fixes."
      >
        <WorkPlan />
      </Card>
      <Card title="How the risk falls, hour by hour" subtitle="Each drop is one step of work.">
        <PlanChart />
      </Card>
      <Card
        title="Which assets matter most"
        subtitle="Share of city risk removed if each asset is secured, next to the CVSS score a score-first list would use."
      >
        <FixFirst />
      </Card>
      <Card
        id="try"
        title="Try your own fixes"
        subtitle="Pick an action and where to apply it. Fixes add up; nothing is saved."
      >
        <TryFix />
      </Card>
    </>
  )
}
