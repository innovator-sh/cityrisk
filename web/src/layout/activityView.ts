import type { IconName } from '../components/Icon'
import { fmtPct, fmtPhe } from '../format'
import type { ActivityEvent, ActivityKind } from '../state/activity'

export const KIND_ICON: Record<ActivityKind, IconName> = {
  replay: 'bolt',
  whatif: 'shield',
  flaw: 'alert',
  refused: 'info',
  plan: 'chart',
  assumption: 'cog',
  scenario: 'map',
  feeds: 'layers',
}

/** Formats an event's number the way the event is about it (percent change or PHE). */
export const effectFormat = (e: ActivityEvent) =>
  e.effectFormat === 'pct' ? (v: number) => fmtPct(v, 1, true) : fmtPhe
