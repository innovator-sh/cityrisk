import { useCity, usePlan } from '../api/hooks'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { Term } from '../components/Term'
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
  const planned = oursSteps[oursSteps.length - 1]?.city_risk_after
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
          <dt className="text-[13px] text-ink3">
            <Term k="cityRisk" />
          </dt>
          <dd className="text-xl font-medium tracking-tight">
            {city.data ? <Num n={city.data.city_risk} format={fmtPhe} unit="PHE" /> : '…'}
          </dd>
          {city.data?.band ? (
            <dd className="mt-0.5 text-[13px] text-ink3">
              <Term k="likelyRange" /> <Num n={city.data.band.p10} format={fmtPhe} /> to{' '}
              <Num n={city.data.band.p90} format={fmtPhe} unit="PHE" />
            </dd>
          ) : null}
        </div>
        <div className="border-l border-line2 px-6">
          <dt className="text-[13px] text-ink3">
            <Term k="threatLevel" />
          </dt>
          <dd className="text-xl font-medium tracking-tight">
            {city.data ? LEVEL[city.data.threat_level.level] : '…'}
            <ProvenanceMark
              badge={{ kind: 'ASSUMPTION', detail: 'threat_level_ratios: elevated 1.1, high 1.3' }}
            />
          </dd>
        </div>
        <div className="border-l border-line2 pl-6">
          <dt className="text-[13px] text-ink3">City risk after 40 h of fixes</dt>
          <dd className="text-xl font-medium tracking-tight">
            {planned ? (
              <Num n={planned} format={fmtPhe} unit="PHE" />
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
