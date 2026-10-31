import type { BadgeKind } from '../api/types'

/** Word shown when "Sources" is on, and the short name used in the tooltip. */
export const KIND_LABEL: Record<BadgeKind, string> = {
  FEED: 'Feed',
  GRAPH: 'Graph',
  MODEL: 'Model',
  ASSUMPTION: 'Assumption',
  SYNTHETIC: 'Synthetic',
}

export const KIND_HELP: Record<BadgeKind, string> = {
  FEED: 'From a cached public source.',
  GRAPH: 'Computed by the risk engine.',
  MODEL: 'From a trained model.',
  ASSUMPTION: 'A setting you can change.',
  SYNTHETIC: 'Generated for this demo city.',
}
