import { useMemo, useState } from 'react'
import { describeError } from '../api/client'
import { useActions, useAsset, useAssets, useGraph, useWhatIf } from '../api/hooks'
import type { ActionId, ActionRef, WhatIfOut } from '../api/types'
import { Num } from '../components/Num'
import { ACTION_LABEL, fmtPct, fmtPhe } from '../format'
import { useActivity } from '../state/activity'

interface Option {
  value: string
  label: string
}

const same = (a: ActionRef, b: ActionRef) => a.id === b.id && a.target === b.target

/**
 * What-if (P6-4 WhatIfPanel, P6-7 rules): choose an action and a target, apply it, and see the
 * change in city risk. The applied actions are a client-side list sent with every /whatif call;
 * nothing is stored on the server. A refusal (the OT rule) shows its reason and clickable
 * alternatives. The panel never computes a delta: it shows the API's before, after and percent.
 */
export function TryFix({ onApplied }: { onApplied?: () => void }) {
  const catalogue = useActions()
  const assets = useAssets()
  const network = useGraph('network')
  const dependency = useGraph('dependency')
  const whatif = useWhatIf()
  const { log } = useActivity()

  const actions = catalogue.data ?? []
  const [actionId, setActionId] = useState<ActionId>('segment')
  const [target, setTarget] = useState('')
  const [vulnAsset, setVulnAsset] = useState('')
  const [list, setList] = useState<ActionRef[]>([])

  const action = actions.find((a) => a.id === actionId)
  const names = useMemo(
    () => new Map((assets.data ?? []).map((a) => [a.asset_id, a.name])),
    [assets.data],
  )
  const detail = useAsset(action?.target === 'vuln' && vulnAsset ? vulnAsset : null)

  const options: Option[] = useMemo(() => {
    if (!action) return []
    if (action.target === 'edge') {
      return (network.data?.elements.edges ?? []).map((e) => ({
        value: `${e.data.source}->${e.data.target}`,
        label: `${names.get(e.data.source) ?? e.data.source} → ${names.get(e.data.target) ?? e.data.target}`,
      }))
    }
    if (action.target === 'asset') {
      return (assets.data ?? []).map((a) => ({ value: a.asset_id, label: a.name }))
    }
    if (action.target === 'dependency') {
      const seen = new Map<string, Option>()
      for (const e of dependency.data?.elements.edges ?? []) {
        const g = e.data.redundancy_group
        if (g && !seen.has(g)) {
          seen.set(g, {
            value: g,
            label: `${names.get(e.data.source) ?? e.data.source} → ${names.get(e.data.target) ?? e.data.target} (${e.data.dep_type})`,
          })
        }
      }
      return [...seen.values()]
    }
    return (detail.data?.vulns ?? []).map((v) => ({
      value: `${vulnAsset}:${v.cve_id}`,
      label: v.cve_id,
    }))
  }, [action, network.data, dependency.data, assets.data, names, detail.data, vulnAsset])

  function run(next: ActionRef[]) {
    setList(next)
    if (!next.length) {
      whatif.reset()
      return
    }
    whatif.mutate(
      { actions: next },
      {
        onSuccess: (r: WhatIfOut) => {
          const last = next[next.length - 1]
          log({
            kind: r.refusals.length ? 'refused' : 'whatif',
            title: r.refusals.length
              ? `${ACTION_LABEL[last.id]} refused`
              : `What-if: ${ACTION_LABEL[last.id]}`,
            detail: r.refusals[0]?.reason,
            effect: r.delta_pct,
            effectFormat: 'pct',
            source: 'GRAPH',
            status: r.refusals.length ? 'Refused' : 'Applied',
          })
          onApplied?.()
        },
      },
    )
  }

  const apply = () => {
    if (!target) return
    const next = { id: actionId, target }
    if (!list.some((x) => same(x, next))) run([...list, next])
  }

  const result = whatif.data
  const label = (r: ActionRef) => {
    const t = r.target.includes('->')
      ? r.target
          .split('->')
          .map((x) => names.get(x) ?? x)
          .join(' → ')
      : (names.get(r.target.split(':')[0]) ?? r.target) +
        (r.target.includes(':') ? ` (${r.target.split(':')[1]})` : '')
    return `${ACTION_LABEL[r.id]}: ${t}`
  }

  return (
    <section id="try" className="mb-16">
      <h2 className="max-w-[30ch] text-[22px] font-semibold leading-tight tracking-tight">
        Try a fix
      </h2>
      <p className="mt-2 max-w-[64ch] text-[15px] text-ink2">
        Pick an action and where to apply it to see how much city-wide risk it removes. You can add
        several fixes and reset at any time; nothing is saved.
      </p>
      <div className="mt-6 grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-3">
          <label className="text-[13px] text-ink3" htmlFor="tf-action">
            Action
          </label>
          <select
            id="tf-action"
            className="h-10 rounded-r2 border border-line2 bg-surface px-3"
            value={actionId}
            onChange={(e) => {
              setActionId(e.target.value as ActionId)
              setTarget('')
              setVulnAsset('')
            }}
          >
            {actions.map((a) => (
              <option key={a.id} value={a.id}>
                {ACTION_LABEL[a.id]}
              </option>
            ))}
          </select>
          {action ? <p className="text-[13px] text-ink3">{action.description}</p> : null}
          {action?.target === 'vuln' ? (
            <>
              <label className="text-[13px] text-ink3" htmlFor="tf-asset">
                Asset
              </label>
              <select
                id="tf-asset"
                className="h-10 rounded-r2 border border-line2 bg-surface px-3"
                value={vulnAsset}
                onChange={(e) => {
                  setVulnAsset(e.target.value)
                  setTarget('')
                }}
              >
                <option value="">Choose an asset</option>
                {(assets.data ?? [])
                  .filter((a) => a.cvss_max)
                  .map((a) => (
                    <option key={a.asset_id} value={a.asset_id}>
                      {a.name}
                    </option>
                  ))}
              </select>
            </>
          ) : null}
          <label className="text-[13px] text-ink3" htmlFor="tf-target">
            {action?.target === 'edge'
              ? 'Link'
              : action?.target === 'dependency'
                ? 'Supply'
                : action?.target === 'vuln'
                  ? 'Flaw'
                  : 'Asset'}
          </label>
          <select
            id="tf-target"
            className="h-10 rounded-r2 border border-line2 bg-surface px-3"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
          >
            <option value="">Choose…</option>
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={apply}
              disabled={!target || whatif.isPending}
              className="h-10 rounded-r2 bg-accent-bg px-5 text-[14px] font-medium text-white hover:brightness-110 disabled:opacity-40"
            >
              Apply
            </button>
            <button
              type="button"
              onClick={() => run([])}
              disabled={!list.length}
              className="h-10 rounded-r2 border border-line2 px-5 text-[14px] hover:bg-hover disabled:opacity-40"
            >
              Reset
            </button>
          </div>
          {list.length ? (
            <ul className="mt-1 flex flex-col gap-1 text-[13.5px]" aria-label="Applied fixes">
              {list.map((x) => (
                <li
                  key={`${x.id}|${x.target}`}
                  className="flex items-center justify-between gap-2 rounded-r1 bg-surface px-3 py-2"
                >
                  <span>{label(x)}</span>
                  <button
                    type="button"
                    aria-label={`Remove ${label(x)}`}
                    className="text-ink3 hover:text-ink"
                    onClick={() => run(list.filter((y) => !same(x, y)))}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>

        <div className="rounded-r3 border border-line bg-surface p-5" aria-live="polite">
          {whatif.isPending ? (
            <div className="space-y-3" aria-label="Calculating">
              <div className="h-6 w-2/3 animate-pulse rounded bg-line" />
              <div className="h-10 w-1/2 animate-pulse rounded bg-line" />
            </div>
          ) : result ? (
            <div data-testid="whatif-result">
              <div className="text-[13px] text-ink3">City risk after your fixes</div>
              <div className="mt-1 flex flex-wrap items-baseline gap-3">
                <span className="text-ink3">
                  <Num n={result.before} format={fmtPhe} unit="PHE" />
                </span>
                <span aria-hidden>→</span>
                <span className="text-2xl font-medium tracking-tight">
                  <Num n={result.after} format={fmtPhe} unit="PHE" />
                </span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[13px] font-medium ${
                    result.delta_pct.value < 0 ? 'bg-good/15 text-good' : 'bg-risk/15 text-risk'
                  }`}
                >
                  <Num n={result.delta_pct} format={(v) => fmtPct(v, 1, true)} />
                </span>
              </div>
              {result.changed_assets.length ? (
                <p className="mt-3 text-[13px] text-ink3">
                  {result.changed_assets.length} assets became more or less likely to be
                  compromised.
                </p>
              ) : null}
              {result.refusals.map((r) => (
                <div
                  key={`${r.action.id}|${r.action.target}`}
                  className="mt-4 rounded-r2 bg-surface2 p-3 text-[13.5px]"
                >
                  <p className="text-warn">{r.reason}</p>
                  {r.alternatives.length ? (
                    <div className="mt-2">
                      <div className="text-ink3">Try instead:</div>
                      <div className="mt-1 flex flex-wrap gap-2">
                        {r.alternatives.map((alt) => (
                          <button
                            key={`${alt.id}|${alt.target}`}
                            type="button"
                            className="rounded-full border border-line2 px-3 py-1 hover:bg-hover"
                            onClick={() => run([...list.filter((x) => !same(x, r.action)), alt])}
                          >
                            {label(alt)}
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          ) : whatif.isError ? (
            <p role="alert" className="text-risk">
              {describeError(whatif.error, 'The what-if could not be calculated')}
            </p>
          ) : (
            <p className="text-ink3">Apply a fix to see the effect on city risk.</p>
          )}
        </div>
      </div>
    </section>
  )
}
