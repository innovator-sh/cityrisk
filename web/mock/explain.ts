/**
 * Template explainer for the mock (P7 owns the real one, phase_7_explainer_compliance.md).
 * Text only: every number in a sentence is read from the recorded detail, never computed here.
 */
import type { AssetDetail, Explain } from '../src/api/types'
import { ACTION_LABEL, fmtDriver } from '../src/format'

const pct = (n: number) => `${n.toFixed(1)}%`

export function explainFor(a: AssetDetail): Explain {
  const why: string[] = [`${fmtDriver(a.top_driver)}.`]
  const kev = a.vulns.filter((v) => v.in_kev).map((v) => v.cve_id)
  if (kev.length)
    why.push(`${kev.join(', ')} ${kev.length > 1 ? 'are' : 'is'} on the CISA exploited list.`)
  if (!a.record.patchable)
    why.push('This device cannot be patched in place, so the planner offers other fixes.')
  const options = [...new Set(a.controls.filter((c) => c.targets.some((t) => !t.refused)))].map(
    (c) => ACTION_LABEL[c.action_id].toLowerCase(),
  )
  return {
    summary:
      a.G_share.value > 0
        ? `${a.name} accounts for ${pct(a.G_share.value)} of expected city losses.`
        : `${a.name} has no measurable effect on city risk.`,
    why,
    fix: options.length
      ? `Fixes to compare: ${options.join(', ')}.`
      : 'No fix applies to this asset directly.',
    grounding: { stripped: 0, template_used: true },
  }
}
