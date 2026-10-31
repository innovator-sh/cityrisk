import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import { clock, useActivity } from '../state/activity'
import { effectFormat, KIND_ICON } from './activityView'

const SHOWN = 6

/**
 * Recent activity rail (reference: Image 2). Newest first; each card opens the full table.
 * Events are the session log from state/activity.tsx (no API route exists for them, D-608).
 */
export function RecentActivity() {
  const { events } = useActivity()
  return (
    <aside
      aria-label="Recent activity"
      className="sticky top-[60px] flex h-[calc(100vh-60px)] flex-col border-l border-line px-4 py-6"
    >
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-base font-semibold tracking-tight">Recent activity</h2>
        <a
          href="#/activity"
          className="inline-flex h-8 items-center gap-1.5 rounded-r1 px-3 text-[13.5px] text-ink2 hover:bg-hover hover:text-ink"
        >
          Open all
          <Icon name="arrow" className="h-4 w-4" />
        </a>
      </div>
      {events.length === 0 ? (
        <p className="text-[14px] text-ink3">
          Nothing yet. Apply a fix, run a replay or switch scenario and it will show up here.
        </p>
      ) : (
        <ul className="flex min-h-0 flex-col gap-2 overflow-y-auto">
          {events.slice(0, SHOWN).map((e) => (
            <li key={e.id}>
              <a
                href="#/activity"
                className="grid grid-cols-[20px_1fr_16px] items-start gap-3 rounded-r2 bg-surface p-3 hover:bg-hover"
              >
                <span
                  className={e.kind === 'flaw' || e.kind === 'replay' ? 'text-risk' : 'text-ink2'}
                >
                  <Icon name={KIND_ICON[e.kind]} />
                </span>
                <span>
                  <span className="block text-[14px] font-medium leading-snug">{e.title}</span>
                  <span className="mt-0.5 flex justify-between gap-3 text-[13px] text-ink3">
                    <span>
                      {e.effect ? (
                        <Num n={e.effect} format={effectFormat(e)} />
                      ) : (
                        (e.detail ?? e.status)
                      )}
                    </span>
                    <span className="shrink-0">{clock(e.ts)}</span>
                  </span>
                </span>
                <span className="mt-0.5 text-ink3">
                  <Icon name="arrow" className="h-4 w-4" />
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
