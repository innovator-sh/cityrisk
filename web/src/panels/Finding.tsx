import { useCity, usePlan } from '../api/hooks'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { fmtPct, fmtPhe } from '../format'
import { useSelection } from '../state/selection'
import { GraphPanel } from './GraphPanel'

const LEVEL = { baseline: 'Baseline', elevated: 'Elevated', high: 'High' } as const

/**
 * The page opens with the answer in plain language, built from API data (never hard-coded), then
 * three status values, then the graph. No hero number: the sentence carries the finding.
 */
export function Finding() {
  const city = useCity()
  const plan = usePlan(40)
  const { open } = useSelection()
  const top = city.data?.top[0]

  if (city.isError) {
    return (
      <section id="path" className="mb-16" role="alert">
        <h1 className="text-[32px] font-semibold leading-tight tracking-tight">
          The city data did not load
        </h1>
        <p className="mt-3 max-w-[62ch] text-[15.5px] text-ink2">
          Check that the API is running (<code>make run</code>) or start the mock with{' '}
          <code>npm run dev:mock</code>, then reload.
        </p>
      </section>
    )
  }

  const oursSteps = plan.data?.ours ?? []
  const removed = oursSteps[oursSteps.length - 1]?.cumulative_removed
  return (
    <section id="path" className="mb-16">
      <h1 className="max-w-[30ch] text-[32px] font-semibold leading-[1.15] tracking-[-0.02em]">
        {top ? `${top.name} is the biggest risk to the city` : 'Loading the city'}
      </h1>
      {top ? (
        <p className="mt-3 max-w-[62ch] text-[15.5px] text-ink2">
          Securing it removes <Num n={top.G_share} format={(v) => fmtPct(v, 1)} /> of expected
          losses.{' '}
          <button
            type="button"
            onClick={() => open(top.asset_id, 'why')}
            className="text-accent underline-offset-4 hover:underline"
          >
            See why
          </button>
        </p>
      ) : null}
      <dl className="mt-6 flex" aria-label="City status">
        <div className="pr-6">
          <dt className="text-[13px] text-ink3">City risk</dt>
          <dd className="text-xl font-medium tracking-tight">
            {city.data ? <Num n={city.data.city_risk} format={fmtPhe} unit="PHE" /> : '…'}
          </dd>
        </div>
        <div className="border-l border-line2 px-6">
          <dt className="text-[13px] text-ink3">Threat level</dt>
          <dd className="text-xl font-medium tracking-tight">
            {city.data ? LEVEL[city.data.threat_level.level] : '…'}
            <ProvenanceMark
              badge={{ kind: 'ASSUMPTION', detail: 'threat_level_ratios: elevated 1.1, high 1.3' }}
            />
          </dd>
        </div>
        <div className="border-l border-line2 pl-6">
          <dt className="text-[13px] text-ink3">Removed by the plan in 40 h</dt>
          <dd className="text-xl font-medium tracking-tight">
            {removed ? (
              <Num n={removed} format={fmtPhe} unit="PHE" />
            ) : plan.isError ? (
              <span className="text-base font-normal text-ink3">Not available yet</span>
            ) : (
              '…'
            )}
          </dd>
        </div>
      </dl>
      <GraphPanel />
    </section>
  )
}
