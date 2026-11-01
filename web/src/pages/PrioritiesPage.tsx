import type { ReactNode } from 'react'
import { usePlan } from '../api/hooks'
import { Num } from '../components/Num'
import { fmtHours, fmtPhe } from '../format'
import { FixFirst } from '../panels/FixFirst'
import { PlanChart } from '../panels/PlanChart'
import { TryFix } from '../panels/TryFix'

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
      <h1 className="mt-2 max-w-[28ch] text-[30px] font-semibold leading-[1.15] tracking-tight">
        {title}
      </h1>
      {children ? (
        <p className="mt-3 max-w-[70ch] text-[15.5px] leading-relaxed text-ink2">{children}</p>
      ) : null}
    </header>
  )
}

export function Card({
  title,
  subtitle,
  children,
  id,
}: {
  title: string
  subtitle?: string
  children: ReactNode
  id?: string
}) {
  return (
    <section id={id} className="mb-6 rounded-r3 border border-line bg-surface p-6">
      <h2 className="text-[18px] font-semibold tracking-tight">{title}</h2>
      {subtitle ? <p className="mt-1 max-w-[72ch] text-[14px] text-ink2">{subtitle}</p> : null}
      <div className="mt-5">{children}</div>
    </section>
  )
}

function Outcome() {
  const plan = usePlan(40)
  const p = plan.data
  const oursEnd = p?.ours_curve[p.ours_curve.length - 1]?.city_risk
  const baseEnd = p?.baseline_curve[p.baseline_curve.length - 1]?.city_risk
  const tile = 'rounded-r3 border border-line bg-surface p-5'
  return (
    <div className="mb-6 grid grid-cols-3 gap-4" data-testid="plan-outcome">
      <div className={tile}>
        <p className="text-[13px] text-ink3">City risk today</p>
        <p className="mt-1 text-[28px] font-semibold leading-tight tracking-tight">
          {p ? <Num n={p.before} format={fmtPhe} unit="PHE" /> : '…'}
        </p>
        <p className="mt-1 text-[13px] text-ink2">expected service loss over 24 hours</p>
      </div>
      <div className={`${tile} border-accent/50`}>
        <p className="text-[13px] text-accent">CityRisk plan</p>
        <p className="mt-1 text-[28px] font-semibold leading-tight tracking-tight">
          {oursEnd ? <Num n={oursEnd} format={fmtPhe} unit="PHE" /> : '…'}
        </p>
        <p className="mt-1 text-[13px] text-ink2">
          left after {p ? <Num n={p.budget_hours} format={fmtHours} /> : '…'} of work, fixing what
          removes most risk per hour
        </p>
      </div>
      <div className={tile}>
        <p className="text-[13px] text-ink3">Patching by CVSS score</p>
        <p className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink2">
          {baseEnd ? <Num n={baseEnd} format={fmtPhe} unit="PHE" /> : '…'}
        </p>
        <p className="mt-1 text-[13px] text-ink2">left after the same hours, highest score first</p>
      </div>
    </div>
  )
}

/** What to fix first: the plan against CVSS-first, the ranking, and a free what-if builder. */
export function PrioritiesPage() {
  return (
    <>
      <PageHeader
        eyebrow="Priorities"
        title="Fix what protects the city most, not what scores highest"
      >
        Every asset is ranked by how much city-wide risk disappears if it is secured. The same
        engine plans the work hour by hour and compares it with the usual approach of patching the
        highest CVSS scores first.
      </PageHeader>
      <Outcome />
      <Card
        title="City risk as the work gets done"
        subtitle="Each step is one fix; the curves show the risk left after each hour of work."
      >
        <PlanChart />
      </Card>
      <Card
        title="Fix these first"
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
