import { useCity, useHealth } from '../api/hooks'
import { Icon, type IconName } from '../components/Icon'
import type { Route } from '../useRoute'

const SECTIONS: { href: string; label: string; icon: IconName }[] = [
  { href: '#path', label: 'Attack path', icon: 'route' },
  { href: '#fix', label: 'Fix first', icon: 'list' },
  { href: '#try', label: 'Try a fix', icon: 'sliders' },
  { href: '#plan', label: 'Plan', icon: 'chart' },
  { href: '#threat', label: 'Threat over time', icon: 'pulse' },
  { href: '#under-the-hood', label: 'Assumptions', icon: 'doc' },
]

function Item({
  href,
  label,
  icon,
  on,
}: {
  href: string
  label: string
  icon: IconName
  on?: boolean
}) {
  return (
    <a
      href={href}
      aria-current={on ? 'page' : undefined}
      className={`flex h-9 items-center gap-3 rounded-r2 px-3 text-[14px] hover:bg-hover hover:text-ink ${
        on ? 'bg-hover font-medium text-ink' : 'text-ink2'
      }`}
    >
      <span className={on ? 'text-accent' : ''}>
        <Icon name={icon} />
      </span>
      {label}
    </a>
  )
}

export function Sidebar({ route }: { route: Route }) {
  const health = useHealth()
  const city = useCity()
  return (
    <nav
      aria-label="Main"
      className="sticky top-[60px] flex h-[calc(100vh-60px)] flex-col gap-1 border-r border-line px-3 py-4"
    >
      <Item href="#/" label="Overview" icon="home" on={route === 'overview'} />
      {SECTIONS.map((s) => (
        <Item key={s.href} {...s} />
      ))}
      <div className="h-4" />
      <Item href="#/activity" label="Activity" icon="clock" on={route === 'activity'} />
      <p className="mt-auto border-t border-line p-3 text-[12.5px] text-ink3">
        Synthetic city, {city.data?.asset_count ?? '…'} assets, seed {health.data?.seed ?? '…'}
      </p>
    </nav>
  )
}
