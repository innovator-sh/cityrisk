import { useState } from 'react'
import Markdown from 'react-markdown'
import { useAssumptions, useModelCard, usePutAssumptions, useResetAssumptions } from '../api/hooks'
import type { AssumptionItem } from '../api/types'
import { assumptionLabel } from '../assumptionLabels'
import { Num } from '../components/Num'
import { useActivity } from '../state/activity'

const fmtAssumption = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(2))

function Slider({ item }: { item: AssumptionItem }) {
  const put = usePutAssumptions()
  const { log } = useActivity()
  const [draft, setDraft] = useState(item.value.value)
  const commit = () => {
    if (draft === item.value.value) return
    put.mutate(
      { [item.key]: draft },
      {
        onSuccess: () =>
          log({
            kind: 'assumption',
            title: `Assumption changed: ${item.key}`,
            detail: 'This session only',
            source: 'ASSUMPTION',
            status: 'Session',
          }),
      },
    )
  }
  return (
    <input
      type="range"
      aria-label={`Set ${item.key}`}
      min={item.min?.value ?? 0}
      max={item.max?.value ?? 1}
      step={0.01}
      value={draft}
      onChange={(e) => setDraft(Number(e.target.value))}
      onPointerUp={commit}
      onKeyUp={commit}
      className="w-40 accent-accent"
    />
  )
}

function Assumptions() {
  const a = useAssumptions()
  const reset = useResetAssumptions()
  const { log } = useActivity()
  const [all, setAll] = useState(false)
  if (a.isLoading) return <p className="text-ink3">Loading the assumptions…</p>
  if (!a.data) return <p className="text-ink3">The assumptions are not available.</p>
  const items = a.data.items.filter((it) => all || it.editable)
  return (
    <div>
      <p className="mb-4 max-w-[64ch] text-[14px] text-ink2">
        The settings the engine uses. Probabilities can be changed for this session only; the
        settings file is never modified.{' '}
        <button
          type="button"
          onClick={() => setAll((v) => !v)}
          className="text-accent underline-offset-4 hover:underline"
        >
          {all ? 'Show only the ones you can change' : `Show all ${a.data.items.length} settings`}
        </button>
        {a.data.overridden.length ? (
          <>
            {' '}
            <button
              type="button"
              onClick={() =>
                reset.mutate(undefined, {
                  onSuccess: () =>
                    log({
                      kind: 'assumption',
                      title: 'Assumptions reset to the defaults',
                      source: 'ASSUMPTION',
                      status: 'Reset',
                    }),
                })
              }
              className="text-accent underline-offset-4 hover:underline"
            >
              Reset {a.data.overridden.length} changed
            </button>
          </>
        ) : null}
      </p>
      <table className="w-full text-[14px]">
        <thead>
          <tr className="border-b border-line2 text-left text-[13px] text-ink3">
            <th className="pb-2 font-normal">Setting</th>
            <th className="pb-2 text-right font-normal">Value</th>
            <th className="pb-2 pl-6 font-normal">Change</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.key} className="border-b border-line">
              <td className="py-2.5 pr-4">
                <span className="block">{assumptionLabel(it.key)}</span>
                <span className="block text-[12px] text-ink3">{it.key}</span>
              </td>
              <td className="py-2.5 text-right">
                <Num n={it.value} format={fmtAssumption} />
              </td>
              <td className="py-2.5 pl-6">
                {it.editable && it.min && it.max ? (
                  <Slider item={it} />
                ) : (
                  <span className="text-ink3">Fixed</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ModelCard() {
  const m = useModelCard()
  if (m.isLoading) return <p className="text-ink3">Loading the model card…</p>
  if (!m.data) return <p className="text-ink3">The model card is not available.</p>
  return (
    <div className="grid gap-8 md:grid-cols-2">
      <div className="text-[14.5px] leading-relaxed text-ink2 [&_h1]:mb-2 [&_h1]:text-lg [&_h1]:font-semibold [&_h1]:text-ink [&_p]:mb-3 [&_strong]:font-medium [&_strong]:text-ink">
        <Markdown>{m.data.markdown}</Markdown>
      </div>
      <table className="h-fit text-[14px]">
        <thead>
          <tr className="border-b border-line2 text-left text-[13px] text-ink3">
            <th className="pb-2 font-normal">Model</th>
            <th className="pb-2 font-normal">Metric</th>
            <th className="pb-2 text-right font-normal">Value</th>
            <th className="pb-2 pl-4 font-normal">Gate</th>
          </tr>
        </thead>
        <tbody>
          {m.data.metrics.map((x) => (
            <tr key={`${x.model}|${x.metric}|${x.split}`} className="border-b border-line">
              <td className="py-2.5">{x.model}</td>
              <td className="py-2.5">
                {x.metric} on {x.split}
              </td>
              <td className="py-2.5 text-right">
                <Num n={x.value} format={(v) => v.toFixed(2)} />
              </td>
              <td className="py-2.5 pl-4">{x.gate_passed ? 'Passed' : 'Not passed'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** P6-4 AssumptionsPanel and ModelCardPanel, behind two tabs at the bottom of the page. */
export function UnderTheHood() {
  const [tab, setTab] = useState<'assumptions' | 'model'>('assumptions')
  return (
    <section id="under-the-hood" className="mb-16">
      <h2 className="max-w-[30ch] text-[22px] font-semibold leading-tight tracking-tight">
        Assumptions and model
      </h2>
      <div
        role="tablist"
        aria-label="Assumptions and model"
        className="mt-5 flex gap-6 border-b border-line"
      >
        {(
          [
            ['assumptions', 'Assumptions'],
            ['model', 'Model card'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`relative h-10 text-[14px] ${tab === id ? 'font-medium text-ink' : 'text-ink3 hover:text-ink'}`}
          >
            {label}
            {tab === id ? <span className="absolute inset-x-0 -bottom-px h-0.5 bg-accent" /> : null}
          </button>
        ))}
      </div>
      <div className="pt-5">{tab === 'assumptions' ? <Assumptions /> : <ModelCard />}</div>
    </section>
  )
}
