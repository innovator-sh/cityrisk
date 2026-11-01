import { useCity } from '../api/hooks'
import { Icon, type IconName } from '../components/Icon'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { fmtPhe } from '../format'
import { ROLES } from '../roles'
import { useRole } from '../state/role'
import { useRunTask } from '../useRunTask'
import type { Route } from '../useRoute'

const LEVEL = { baseline: 'Normal', elevated: 'Elevated', high: 'High' } as const

const ITEMS: { route: Route; href: string; label: string; hint: string; icon: IconName }[] = [
  {
    route: 'start',
    href: '#/start',
    label: 'Start here',
    hint: 'Your role and shortcuts',
    icon: 'home',
  },
  { route: 'city', href: '#/', label: 'City', hint: 'Map and attack simulation', icon: 'map' },
  {
    route: 'priorities',
    href: '#/priorities',
    label: 'Priorities',
    hint: 'What to fix first',
    icon: 'list',
  },
  {
    route: 'live',
    href: '#/live',
    label: 'Live detection',
    hint: 'Replay real attack data',
    icon: 'pulse',
  },
  {
    route: 'model',
    href: '#/model',
    label: 'Model',
    hint: 'Assumptions and evidence',
    icon: 'sliders',
  },
  {
    route: 'activity',
    href: '#/activity',
    label: 'Activity',
    hint: 'What happened this session',
    icon: 'clock',
  },
]

function CityNow() {
  const city = useCity()
  const c = city.data
  const level = c?.threat_level.level ?? 'baseline'
  return (
    <section className="rounded-r2 border border-line2 bg-surface p-3.5" aria-label="City now">
      <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-ink2">City now</p>
      <p className="mt-2 flex items-center gap-2 text-[15px] font-semibold">
        <span
          className={`h-2.5 w-2.5 rounded-full ${level === 'high' ? 'bg-crit' : level === 'elevated' ? 'bg-warn' : 'bg-good'}`}
          aria-hidden
        />
        Threat level {LEVEL[level]}
        <ProvenanceMark
          badge={{
            kind: 'ASSUMPTION',
            detail: 'threat_level_ratios: elevated at 1.1 x baseline, high at 1.3 x',
          }}
        />
      </p>
      <p className="mt-1 text-[14px] text-ink">
        City risk {c ? <Num n={c.city_risk} format={fmtPhe} unit="PHE" /> : '…'}
      </p>
      <a
        href="#/live"
        className="mt-2 inline-block text-[13.5px] font-semibold text-accent hover:underline"
      >
        Watch live detection
      </a>
    </section>
  )
}

function Shortcuts() {
  const role = useRole()
  const runTask = useRunTask()
  const r = ROLES.find((x) => x.id === role)
  if (!r)
    return (
      <section
        className="rounded-r2 border border-dashed border-line2 p-3.5"
        aria-label="Your shortcuts"
      >
        <p className="text-[14px] font-semibold">Get one-click shortcuts</p>
        <p className="mt-1 text-[13.5px] leading-snug text-ink2">
          Tell us your role and the tasks you need most appear here.
        </p>
        <a
          href="#/start"
          className="mt-2.5 inline-flex h-8 items-center rounded-r2 bg-accent-bg px-3 text-[13.5px] font-semibold text-white hover:brightness-110"
        >
          Choose your role
        </a>
      </section>
    )
  return (
    <section aria-label="Your shortcuts">
      <p className="px-1 text-[12px] font-semibold uppercase tracking-[0.08em] text-ink2">
        Shortcuts for {r.title}
      </p>
      <ul className="mt-2 space-y-1.5">
        {r.tasks.map((t) => (
          <li key={t.title}>
            <button
              type="button"
              onClick={() => runTask(t)}
              className="flex w-full items-start gap-2.5 rounded-r2 border border-line2 bg-surface px-3 py-2.5 text-left text-[13.5px] font-medium leading-snug text-ink hover:border-accent hover:bg-hover"
            >
              <Icon name="play" className="mt-0.5 h-3.5 w-3.5 flex-none text-accent" />
              {t.title}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

/**
 * Main navigation: one screen per part of the story, then the city's live status and the user's
 * shortcuts. Below 1360 px wide it folds to an icon rail so the map keeps its room.
 */
export function Nav({ route }: { route: Route }) {
  return (
    <nav
      aria-label="Main"
      className="flex h-full flex-col overflow-y-auto border-r border-line bg-bg px-2.5 py-4 max-[1360px]:px-2"
    >
      <div className="flex flex-col gap-1">
        {ITEMS.map((it) => {
          const on = it.route === route
          return (
            <a
              key={it.route}
              href={it.href}
              aria-current={on ? 'page' : undefined}
              aria-label={it.label}
              title={`${it.label}: ${it.hint}`}
              className={`group flex items-center gap-3 rounded-r2 px-3 py-2.5 hover:bg-hover max-[1360px]:justify-center max-[1360px]:px-0 ${on ? 'bg-hover' : ''}`}
            >
              <span className={on ? 'text-accent' : 'text-ink2 group-hover:text-ink'}>
                <Icon name={it.icon} />
              </span>
              <span className="min-w-0 max-[1360px]:hidden">
                <span
                  className={`block text-[14px] ${on ? 'font-semibold text-ink' : 'font-medium text-ink2'}`}
                >
                  {it.label}
                </span>
                <span className="block truncate text-[12.5px] text-ink2">{it.hint}</span>
              </span>
            </a>
          )
        })}
      </div>
      <div className="mt-5 space-y-4 border-t border-line pt-5 max-[1360px]:hidden">
        <CityNow />
        <Shortcuts />
      </div>
      <a
        href="#/start"
        className="mt-auto flex items-center gap-2.5 rounded-r2 px-3 pb-1 pt-6 text-[13.5px] font-medium text-ink2 hover:text-ink max-[1360px]:justify-center max-[1360px]:px-0"
        title="How CityRisk works, and the words it uses"
      >
        <Icon name="info" />
        <span className="max-[1360px]:hidden">How it works and glossary</span>
      </a>
    </nav>
  )
}
