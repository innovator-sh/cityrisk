import type { Badge } from '../api/types'
import { KIND_HELP, KIND_LABEL } from './provenance'

/**
 * Provenance mark (defects.md D-602): a small shape after a number. Circle = feed, square = graph,
 * diamond = model, triangle = assumption, ring = synthetic. The tooltip is the API's `badge.detail`;
 * the header "Sources" switch turns the word label on. `data-badge` keeps the guide's e2e check
 * working (every `data-number` has a sibling `data-badge`).
 */
export function ProvenanceMark({ badge }: { badge: Badge }) {
  const label = `${KIND_LABEL[badge.kind]}. ${KIND_HELP[badge.kind]} ${badge.detail}`
  return (
    <i
      className="mark"
      data-badge={badge.kind}
      data-tip={label}
      tabIndex={0}
      role="note"
      aria-label={label}
    >
      <b className="mark-label">{KIND_LABEL[badge.kind]}</b>
    </i>
  )
}
