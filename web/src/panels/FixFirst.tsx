import { useMemo } from 'react'
import { useAssets } from '../api/hooks'
import type { AssetSummary } from '../api/types'
import { Term } from '../components/Term'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { fmtCvss, fmtPct, fmtUrgency, SECTOR_LABEL } from '../format'
import { useSelection } from '../state/selection'

const SHOWN = 5

function Row({ a, decoy = false }: { a: AssetSummary; decoy?: boolean }) {
  const { open } = useSelection()
  return (
    <tr
      className="cursor-pointer border-b border-line hover:bg-hover"
      onClick={() => open(a.asset_id)}
      data-asset={a.asset_id}
    >
      <td className="w-11 py-3.5 pl-3 text-ink3">{a.rank}</td>
      <td className="py-3.5 pr-3">
        <button
          type="button"
          className="text-left font-medium hover:text-accent"
          onClick={(e) => {
            e.stopPropagation()
            open(a.asset_id)
          }}
        >
          {a.name}
        </button>
        <div className="text-[13px] text-ink3">
          {decoy
            ? 'Highest CVSS score in the city, but little effect on risk'
            : SECTOR_LABEL[a.sector]}
        </div>
      </td>
      <td className="py-3.5 pr-3">
        <div className="flex items-center justify-end gap-3">
          <span className="h-1.5 w-28 overflow-hidden rounded-full bg-line" aria-hidden>
            <span
              className={`block h-full rounded-full ${decoy ? 'bg-ink3' : 'bg-risk'}`}
              style={{ width: `${Math.min(100, a.G_share?.value ?? 0)}%` }}
            />
          </span>
          <span className="min-w-[76px] text-right">
            {a.G_share ? <Num n={a.G_share} format={(v) => fmtPct(v, 1)} /> : null}
          </span>
        </div>
      </td>
      <td className="py-3.5 pr-3 text-right">
        {a.cvss_max ? (
          <Num n={a.cvss_max} format={fmtCvss} />
        ) : (
          <span className="text-ink3">No known flaw</span>
        )}
      </td>
      <td className="py-3.5 pr-3 text-right">
        {fmtUrgency(a.urgency)}
        <ProvenanceMark
          badge={{ kind: 'ASSUMPTION', detail: 'urgency_bands: top 5 % in 24 h, next 15 % in 7 d' }}
        />
      </td>
    </tr>
  )
}

/**
 * Assets ranked by the city risk removed if each one is secured (gateway value), next to the CVSS
 * score a score-first list would use. The highest-CVSS asset is always shown, so the gap is visible.
 */
export function FixFirst() {
  const assets = useAssets({ sort: 'gateway_value' })
  const rows = useMemo(() => assets.data ?? [], [assets.data])
  const top = rows.slice(0, SHOWN)
  const decoy = useMemo(() => {
    const byCvss = rows.filter((r) => r.cvss_max)
    // Highest CVSS first; ties keep the API's rank order. Sorting only, no arithmetic.
    byCvss.sort((a, b) => (b.cvss_max?.value ?? 0) - (a.cvss_max?.value ?? 0) || a.rank - b.rank)
    const first = byCvss[0]
    return first && first.rank > SHOWN ? first : null
  }, [rows])

  return (
    <section id="fix" className="mb-16">
      <h2 className="max-w-[30ch] text-[22px] font-semibold leading-tight tracking-tight">
        Fix these first
      </h2>
      <p className="mt-2 max-w-[64ch] text-[15px] text-ink2">
        Assets are ranked by how much city risk goes away if each one is secured, not by CVSS score.
      </p>
      <table className="mt-6 w-full border-collapse text-[14px]">
        <thead>
          <tr className="border-b border-line2 text-left text-[13px] font-normal text-ink3">
            <th className="w-11 pb-2 pl-3 font-normal">#</th>
            <th className="pb-2 font-normal">Asset</th>
            <th className="pb-2 pr-3 text-right font-normal">City risk removed</th>
            <th className="pb-2 pr-3 text-right font-normal">
              <Term k="cvss" />
            </th>
            <th className="pb-2 pr-3 text-right font-normal">
              <Term k="fixWithin" />
            </th>
          </tr>
        </thead>
        <tbody>
          {assets.isLoading ? (
            <tr>
              <td colSpan={5} className="py-6 text-center text-ink3">
                Loading the ranking…
              </td>
            </tr>
          ) : null}
          {top.map((a) => (
            <Row key={a.asset_id} a={a} />
          ))}
          {decoy ? (
            <>
              <tr>
                <td
                  colSpan={5}
                  className="border-b border-line py-2.5 text-center text-[13px] text-ink3"
                >
                  {decoy.rank - SHOWN - 1} more assets
                </td>
              </tr>
              <Row a={decoy} decoy />
            </>
          ) : null}
        </tbody>
      </table>
    </section>
  )
}
