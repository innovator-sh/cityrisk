import { Icon } from '../components/Icon'
import { KIND_HELP, KIND_LABEL } from '../components/provenance'
import type { BadgeKind } from '../api/types'
import { ROLES, type Task } from '../roles'
import { setRole, useRole } from '../state/role'
import { useRunTask } from '../useRunTask'

const STEPS: { title: string; body: string }[] = [
  {
    title: 'Map the city',
    body: '90 critical assets of a synthetic, Mumbai-like city across power, water, telecom, health, transport and smart-city systems, with the network links and supply lines between them.',
  },
  {
    title: 'Predict the attack',
    body: 'Public vulnerability feeds and trained models give each asset a chance of being taken over; thousands of simulated attacks find the likely ways in.',
  },
  {
    title: 'Measure the damage',
    body: 'A 24-hour outage model follows power and water failures into the services that depend on them, counted as person-hours of essential service lost.',
  },
  {
    title: 'Fix what matters',
    body: 'Every fix is scored by how much city-wide risk it removes per hour of work, so the plan protects the city rather than chasing the highest CVSS score.',
  },
]

const GLOSSARY: { term: string; meaning: string }[] = [
  {
    term: 'City risk (PHE)',
    meaning:
      'Expected person-hours of essential service lost in 24 hours, averaged over thousands of simulated attacks. Hospital and life-safety services count more.',
  },
  {
    term: 'Chance of compromise',
    meaning: 'How likely an attacker is to take over the asset, by any route.',
  },
  {
    term: 'Risk removed if secured',
    meaning: 'The share of city risk that disappears if this one asset could not be taken over.',
  },
  {
    term: 'CVSS',
    meaning:
      'The industry severity score of a software flaw (0 to 10). It says how bad a flaw is in general, not how much it matters to this city.',
  },
  {
    term: 'CISA exploited list (KEV)',
    meaning: 'Flaws that attackers are known to be using in the wild.',
  },
  {
    term: 'Control systems (OT)',
    meaning:
      'SCADA servers, PLCs and field devices that run physical processes; many cannot be patched without a shutdown.',
  },
]

const MARKS: BadgeKind[] = ['FEED', 'MODEL', 'GRAPH', 'ASSUMPTION', 'SYNTHETIC']

function TaskButton({ task }: { task: Task }) {
  const runTask = useRunTask()
  const run = () => runTask(task)
  return (
    <button
      type="button"
      onClick={run}
      className="group flex w-full items-start gap-3 rounded-r2 border border-line2 bg-surface2 p-4 text-left hover:border-accent hover:bg-hover"
    >
      <span className="mt-0.5 flex h-7 w-7 flex-none items-center justify-center rounded-full bg-accent-bg text-white">
        <Icon name="play" className="h-3.5 w-3.5" />
      </span>
      <span className="min-w-0">
        <span className="block text-[15px] font-semibold text-ink group-hover:text-accent">
          {task.title}
        </span>
        <span className="mt-0.5 block text-[13.5px] leading-snug text-ink2">{task.body}</span>
      </span>
    </button>
  )
}

/** The user section: pick a role, get the shortcuts that matter for it, learn the words. */
export function StartPage() {
  const role = useRole()
  const chosen = ROLES.find((r) => r.id === role) ?? null
  return (
    <>
      <header className="mb-8">
        <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-accent">
          Start here
        </p>
        <h1 className="mt-2 max-w-[34ch] text-[30px] font-semibold leading-[1.15] tracking-tight">
          See how a cyberattack on the city would unfold, and what to fix first
        </h1>
        <p className="mt-3 max-w-[72ch] text-[15.5px] leading-relaxed text-ink2">
          CityRisk is a digital twin of a Mumbai-like city’s critical services. Tell us who you are
          and we will take you straight to the parts that matter for your work.
        </p>
      </header>

      <section aria-label="Choose your role" className="mb-6">
        <h2 className="mb-3 text-[18px] font-semibold">Who is using CityRisk today?</h2>
        <div className="grid grid-cols-3 gap-3" role="radiogroup">
          {ROLES.map((r) => {
            const on = r.id === role
            return (
              <button
                key={r.id}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setRole(on ? null : r.id)}
                className={`flex items-start gap-3 rounded-r3 border p-4 text-left transition-colors ${on ? 'border-accent bg-accent/10' : 'border-line2 bg-surface hover:bg-hover'}`}
              >
                <span
                  className={`flex h-9 w-9 flex-none items-center justify-center rounded-r2 ${on ? 'bg-accent-bg text-white' : 'bg-surface2 text-ink'}`}
                >
                  <Icon name={r.icon} />
                </span>
                <span className="min-w-0">
                  <span className="block text-[15.5px] font-semibold text-ink">{r.title}</span>
                  <span className="block text-[13px] text-ink2">{r.who}</span>
                  <span className="mt-1.5 block text-[13.5px] text-ink">{r.goal}</span>
                </span>
              </button>
            )
          })}
        </div>
      </section>

      {chosen ? (
        <section
          className="mb-6 rounded-r3 border border-accent/50 bg-surface p-6"
          data-testid="role-shortcuts"
        >
          <h2 className="text-[18px] font-semibold">Your shortcuts as {chosen.title}</h2>
          <p className="mt-1 text-[14px] text-ink2">
            Each one opens the right screen with the work already set up.
          </p>
          <div className="mt-4 grid grid-cols-3 gap-3">
            {chosen.tasks.map((t) => (
              <TaskButton key={t.title} task={t} />
            ))}
          </div>
        </section>
      ) : (
        <p className="mb-6 rounded-r3 border border-dashed border-line2 p-5 text-[14.5px] text-ink">
          Pick a role above to see your shortcuts. You can change it any time from the top bar.
        </p>
      )}

      <div className="grid grid-cols-2 gap-6">
        <section className="rounded-r3 border border-line bg-surface p-6">
          <h2 className="text-[18px] font-semibold">How CityRisk works</h2>
          <ol className="mt-4 space-y-4">
            {STEPS.map((s, i) => (
              <li key={s.title} className="flex gap-3">
                <span className="flex h-7 w-7 flex-none items-center justify-center rounded-full bg-surface2 text-[13px] font-semibold text-ink ring-1 ring-line2">
                  {i + 1}
                </span>
                <span>
                  <span className="block text-[15px] font-semibold">{s.title}</span>
                  <span className="mt-0.5 block text-[14px] leading-relaxed text-ink2">
                    {s.body}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </section>
        <section className="rounded-r3 border border-line bg-surface p-6">
          <h2 className="text-[18px] font-semibold">Words you will see</h2>
          <dl className="mt-4 space-y-3">
            {GLOSSARY.map((g) => (
              <div key={g.term}>
                <dt className="text-[14.5px] font-semibold">{g.term}</dt>
                <dd className="text-[14px] leading-relaxed text-ink2">{g.meaning}</dd>
              </div>
            ))}
          </dl>
          <h3 className="mt-5 text-[14.5px] font-semibold">The small mark after every number</h3>
          <ul className="mt-2 space-y-1.5">
            {MARKS.map((k) => (
              <li key={k} className="flex items-center gap-2 text-[14px] text-ink2">
                <i className="mark" data-badge={k} aria-hidden />
                <span className="font-semibold text-ink">{KIND_LABEL[k]}</span> {KIND_HELP[k]}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  )
}
