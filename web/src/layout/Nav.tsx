import { Icon, type IconName } from '../components/Icon'
import type { Route } from '../useRoute'

const ITEMS: { route: Route; href: string; label: string; hint: string; icon: IconName }[] = [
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

/** Main navigation: one screen per part of the story. */
export function Nav({ route }: { route: Route }) {
  return (
    <nav
      aria-label="Main"
      className="flex h-full flex-col gap-1 border-r border-line bg-bg px-2.5 py-4"
    >
      {ITEMS.map((it) => {
        const on = it.route === route
        return (
          <a
            key={it.route}
            href={it.href}
            aria-current={on ? 'page' : undefined}
            className={`group flex items-center gap-3 rounded-r2 px-3 py-2.5 hover:bg-hover ${on ? 'bg-hover' : ''}`}
          >
            <span className={on ? 'text-accent' : 'text-ink3 group-hover:text-ink2'}>
              <Icon name={it.icon} />
            </span>
            <span className="min-w-0">
              <span
                className={`block text-[14px] ${on ? 'font-semibold text-ink' : 'font-medium text-ink2'}`}
              >
                {it.label}
              </span>
              <span className="block truncate text-[12px] text-ink3">{it.hint}</span>
            </span>
          </a>
        )
      })}
    </nav>
  )
}
