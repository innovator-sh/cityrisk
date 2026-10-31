/**
 * Template explainer for the mock (P7 owns the real one, phase_7_explainer_compliance.md).
 * Text only: every number in a sentence is read from the recorded detail, never computed here.
 */
import type { AssetDetail, Explain } from '../src/api/types'

const pct = (n: number) => `${n.toFixed(1)}%`

export function explainFor(a: AssetDetail): Explain {
  const share = a.G_share ? pct(a.G_share.value) : null
  const why: string[] = [a.top_driver + '.']
  const kev = a.vulns.filter((v) => v.in_kev).map((v) => v.cve_id)
  if (kev.length)
    why.push(`${kev.join(', ')} ${kev.length > 1 ? 'are' : 'is'} on the CISA exploited list.`)
  if (!a.patchable)
    why.push('This device cannot be patched in place, so the planner offers other fixes.')
  const best = a.fixes?.[0]
  return {
    summary: share
      ? `${a.name} accounts for ${share} of expected city losses.`
      : `${a.name} has no measurable effect on city risk.`,
    why,
    fix: best
      ? `Best fix: ${best.action.id.replace(/_/g, ' ')} on ${best.action.target}, which lowers city risk by ${pct(-best.delta_pct.value)}.`
      : 'No fix lowers city risk for this asset.',
    grounding: { stripped: 0, template_used: true },
  }
}
