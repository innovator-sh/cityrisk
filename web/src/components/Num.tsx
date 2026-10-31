import type { Num as ApiNum } from '../api/types'
import { ProvenanceMark } from './ProvenanceMark'
import { Term } from './Term'

interface Props {
  n: ApiNum
  /** Formatting only (see format.ts); never derive a different quantity here. */
  format: (value: number) => string
  /** Unit shown after the value, in a quieter tone. */
  unit?: string
  className?: string
}

/**
 * The only component that renders a number from the API. `data-number` marks the value and the
 * provenance mark right after it carries `data-badge`; the ESLint rule `no-restricted-syntax`
 * forbids reading `.value` of an API number anywhere else in JSX (phase_6 P6-3).
 */
export function Num({ n, format, unit, className }: Props) {
  return (
    <span className={`num-wrap ${className ?? ''}`.trim()}>
      <span data-number>{format(n.value)}</span>
      {unit ? (
        <span className="ml-1 text-[12.5px] text-ink3">
          {unit === 'PHE' ? <Term k="phe" /> : unit}
        </span>
      ) : null}
      <ProvenanceMark badge={n.badge} />
    </span>
  )
}
