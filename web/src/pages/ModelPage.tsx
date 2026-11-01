import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import {
  useAssumptions,
  useCity,
  useModelCard,
  usePutAssumptions,
  useResetAssumptions,
} from '../api/hooks'
import type { AssumptionItem, BadgeKind } from '../api/types'
import { Num } from '../components/Num'
import { KIND_HELP, KIND_LABEL } from '../components/provenance'
import { fmtPhe } from '../format'
import { EFFECT_TEXT, ENGINE_LABEL, GROUPS, type SettingDoc } from '../settingDocs'
import { useActivity } from '../state/activity'
import { clearHashParams, useHashParams } from '../useHashParams'
import { Card, PageHeader } from './PrioritiesPage'

const fmtAssumption = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(2))
const NAMED = new Set(GROUPS.flatMap((g) => Object.keys(g.keys)))
const LABEL = new Map(GROUPS.flatMap((g) => Object.entries(g.keys).map(([k, d]) => [k, d.label])))

function Slider({ item, label }: { item: AssumptionItem; label: string }) {
  const put = usePutAssumptions()
  const { log } = useActivity()
  const [draft, setDraft] = useState(item.value.value)
  useEffect(() => setDraft(item.value.value), [item.value.value])
  const lo = item.min?.value ?? 0
  const hi = item.max?.value ?? 1
  const commit = () => {
    if (draft === item.value.value) return
    put.mutate(
      { [item.key]: draft },
      {
        onSuccess: () =>
          log({
            kind: 'assumption',
            title: `Setting changed: ${label}`,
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
      aria-label={`Set ${label}`}
      min={lo}
      max={hi}
      step={hi - lo > 10 ? 1 : 0.01}
      value={draft}
      onChange={(e) => setDraft(Number(e.target.value))}
      onPointerUp={commit}
      onKeyUp={commit}
      className="w-full accent-accent"
    />
  )
}

const MODEL_NAME: Record<string, { title: string; body: string; feeds: string }> = {
  cve_xgb: {
    title: 'Exploit likelihood',
    body: 'Predicts which published flaws attackers will use, for CVEs without a public exploit score.',
    feeds: 'Feeds each asset’s chance of compromise.',
  },
  hai_if: {
    title: 'Water-plant anomaly detector',
    body: 'Flags unusual sensor readings in the water treatment process (HAI testbed).',
    feeds: 'Feeds live evidence on the water plant’s control screen (HMI) during replays.',
  },
  msu_rf: {
    title: 'Grid-relay attack classifier',
    body: 'Recognises attack patterns in power-grid phasor measurements (MSU / ORNL).',
    feeds: 'Feeds live evidence on the power control (SCADA) server during replays.',
  },
}

const ORDER: BadgeKind[] = ['FEED', 'MODEL', 'GRAPH', 'ASSUMPTION', 'SYNTHETIC']

function Marks() {
  return (
    <ul className="grid grid-cols-5 gap-3">
      {ORDER.map((k) => (
        <li key={k} className="rounded-r2 border border-line2 bg-surface2 p-3">
          <p className="flex items-center gap-1 text-[14px] font-semibold">
            <i className="mark" data-badge={k} aria-hidden />
            {KIND_LABEL[k]}
          </p>
          <p className="mt-1 text-[13px] leading-snug text-ink2">{KIND_HELP[k]}</p>
        </li>
      ))}
    </ul>
  )
}

/** How the settings flow into the numbers: four stages, the groups that act on each. */
function Flow() {
  const stages = [
    {
      title: 'Chance of compromise',
      body: 'Exploit feeds, the exploit model and weakness floors give each asset its own chance.',
      groups: 'How likely an attack succeeds',
    },
    {
      title: 'Reach',
      body: 'Thousands of simulated attacks start at exposed assets and cross links with these chances.',
      groups: 'Where attackers can start · How far an attack spreads',
    },
    {
      title: 'Impact',
      body: 'A 24-hour outage model follows supply lines into the services that depend on them.',
      groups: 'How losses are counted',
    },
    {
      title: 'City risk and decisions',
      body: 'Expected person-hours lost, the ranking, the plan and the threat level.',
      groups: 'Planning and alerts',
    },
  ]
  return (
    <ol className="grid grid-cols-4 gap-3">
      {stages.map((s, i) => (
        <li key={s.title} className="relative rounded-r2 border border-line2 bg-surface2 p-4">
          <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent">
            Stage {i + 1}
          </p>
          <p className="mt-1 text-[15.5px] font-semibold">{s.title}</p>
          <p className="mt-1 text-[13.5px] leading-snug text-ink2">{s.body}</p>
          <p className="mt-2 text-[13px] font-medium text-ink">Settings: {s.groups}</p>
          {i < stages.length - 1 ? (
            <span
              className="absolute -right-3 top-1/2 z-10 -translate-y-1/2 text-[18px] font-semibold text-accent"
              aria-hidden
            >
              →
            </span>
          ) : null}
        </li>
      ))}
    </ol>
  )
}

/** The experiment: city risk under the current settings, what changed, how to keep it. */
function Experiment({ items, overridden }: { items: AssumptionItem[]; overridden: string[] }) {
  const city = useCity()
  const reset = useResetAssumptions()
  const { log } = useActivity()
  const changed = items.filter((it) => overridden.includes(it.key))
  return (
    <div className="grid grid-cols-[260px_minmax(0,1fr)] gap-6" data-testid="experiment">
      <div className="rounded-r2 border border-line2 bg-surface2 p-4">
        <p className="text-[13px] font-semibold text-ink2">City risk with your settings</p>
        <p className="mt-1 text-[26px] font-semibold leading-tight">
          {city.data ? <Num n={city.data.city_risk} format={fmtPhe} unit="PHE" /> : '…'}
        </p>
        <p className="mt-1 text-[13px] text-ink2">
          Every screen uses these settings until you reset.
        </p>
      </div>
      <div className="text-[14.5px]">
        {changed.length ? (
          <>
            <p className="font-semibold">
              You changed {changed.length === 1 ? 'one setting' : 'these settings'}:
            </p>
            <ul className="mt-2 flex flex-wrap gap-2">
              {changed.map((it) => (
                <li
                  key={it.key}
                  className="rounded-full border border-warn/50 bg-warn/10 px-3 py-1 text-[13.5px]"
                >
                  {LABEL.get(it.key) ?? ENGINE_LABEL[it.key] ?? it.key}:{' '}
                  <Num n={it.default} format={fmtAssumption} /> →{' '}
                  <span className="font-semibold">
                    <Num n={it.value} format={fmtAssumption} />
                  </span>
                </li>
              ))}
            </ul>
            <button
              type="button"
              onClick={() =>
                reset.mutate(undefined, {
                  onSuccess: () =>
                    log({
                      kind: 'assumption',
                      title: 'Settings reset to the defaults',
                      source: 'ASSUMPTION',
                      status: 'Reset',
                    }),
                })
              }
              className="mt-3 rounded-r2 border border-line2 px-3 py-1.5 text-[13.5px] font-semibold hover:bg-hover"
            >
              Reset all to the defaults
            </button>
          </>
        ) : (
          <p>
            Move any slider below and release it: the engine re-runs with your value and every
            number on every screen updates. Changes last for your session only.
          </p>
        )}
        <p className="mt-3 text-ink2">
          To change a default for everyone, edit{' '}
          <code className="rounded bg-surface2 px-1.5 py-0.5 text-ink">
            config/assumptions.yaml
          </code>{' '}
          and restart the API. The same seed always gives the same results, so experiments are
          repeatable.
        </p>
      </div>
    </div>
  )
}

function SettingRow({ item, doc }: { item: AssumptionItem; doc: SettingDoc | null }) {
  const label = doc?.label ?? ENGINE_LABEL[item.key] ?? item.key
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_210px] gap-6 py-4" data-setting={item.key}>
      <div className="min-w-0">
        <p className="flex flex-wrap items-center gap-2 text-[15px] font-semibold">
          {label}
          {item.overridden ? (
            <span className="rounded-full bg-warn/15 px-2 py-0.5 text-[12px] font-semibold text-warn">
              changed
            </span>
          ) : null}
          {doc ? (
            <span className="rounded-full bg-surface2 px-2 py-0.5 text-[12px] font-medium text-ink ring-1 ring-line2">
              {EFFECT_TEXT[doc.effect]}
            </span>
          ) : null}
        </p>
        <p className="mt-1 text-[14px] leading-relaxed text-ink">{doc?.what ?? item.note}</p>
        <p className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-ink2">
          <span>
            Default <Num n={item.default} format={fmtAssumption} />
          </span>
          {item.min && item.max ? (
            <span>
              Allowed <Num n={item.min} format={fmtAssumption} /> to{' '}
              <Num n={item.max} format={fmtAssumption} />
            </span>
          ) : null}
          <span>
            Key <code className="rounded bg-surface2 px-1.5 py-0.5 text-ink">{item.key}</code>
          </span>
        </p>
        {doc && item.note ? <p className="mt-1 text-[13px] text-ink2">Basis: {item.note}</p> : null}
      </div>
      <div className="self-center">
        <p className="mb-1 text-right text-[18px] font-semibold">
          <Num n={item.value} format={fmtAssumption} />
        </p>
        {item.editable && item.min && item.max ? (
          <Slider item={item} label={label} />
        ) : (
          <p className="text-right text-[13px] text-ink2">
            Fixed: it sizes or seeds the computation
          </p>
        )}
      </div>
    </li>
  )
}

function Settings() {
  const a = useAssumptions()
  const [engine, setEngine] = useState(false)
  if (!a.data)
    return (
      <p className="text-ink2">
        {a.isLoading ? 'Loading the settings…' : 'The settings are not available.'}
      </p>
    )
  const byKey = new Map(a.data.items.map((it) => [it.key, it]))
  const rest = a.data.items.filter((it) => !NAMED.has(it.key))
  return (
    <>
      <Card
        title="Your experiment"
        subtitle="Test how sensitive the results are to each assumption."
      >
        <Experiment items={a.data.items} overridden={a.data.overridden} />
      </Card>
      {GROUPS.map((g) => (
        <Card
          key={g.id}
          id={g.id === 'likelihood' ? 'settings' : undefined}
          title={g.title}
          subtitle={`${g.hint} Stage: ${g.stage}.`}
        >
          <ul className="divide-y divide-line">
            {Object.entries(g.keys).map(([key, doc]) => {
              const it = byKey.get(key)
              return it ? <SettingRow key={key} item={it} doc={doc} /> : null
            })}
          </ul>
        </Card>
      ))}
      <Card
        title="Engine settings"
        subtitle="Settings that size or seed the computation. They are fixed through the dashboard so results stay comparable."
        aside={
          <button
            type="button"
            onClick={() => setEngine((v) => !v)}
            className="rounded-r2 border border-line2 px-3 py-1.5 text-[13.5px] font-semibold hover:bg-hover"
          >
            {engine ? 'Hide engine settings' : 'Show engine settings'}
          </button>
        }
      >
        {engine ? (
          <ul className="divide-y divide-line">
            {rest.map((it) => (
              <SettingRow key={it.key} item={it} doc={null} />
            ))}
          </ul>
        ) : (
          <p className="text-[14px] text-ink2">
            Seed, simulated attacks per run, outage horizon and time step, path length, uncertainty
            sampling and the evidence table.
          </p>
        )}
      </Card>
    </>
  )
}

function Models() {
  const m = useModelCard()
  const [open, setOpen] = useState(false)
  if (!m.data)
    return (
      <p className="text-ink2">
        {m.isLoading ? 'Loading the models…' : 'The model card is not available.'}
      </p>
    )
  return (
    <>
      <div className="grid grid-cols-3 gap-4">
        {m.data.metrics.map((x) => {
          const info = MODEL_NAME[x.model] ?? { title: x.model, body: '', feeds: '' }
          return (
            <div
              key={`${x.model}-${x.metric}`}
              className="rounded-r2 border border-line2 bg-surface2 p-4"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="text-[15px] font-semibold">{info.title}</p>
                <span
                  className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${x.gate_passed ? 'bg-good/15 text-good' : 'bg-crit/15 text-crit'}`}
                >
                  {x.gate_passed ? 'Gate passed' : 'Gate failed'}
                </span>
              </div>
              <p className="mt-1 text-[13.5px] leading-snug text-ink2">{info.body}</p>
              <p className="mt-3 text-[26px] font-semibold leading-none">
                <Num n={x.value} format={(v) => v.toFixed(2)} />
              </p>
              <p className="mt-1 text-[13px] text-ink">
                {x.metric} on held-out data ({x.split})
              </p>
              <p className="mt-2 text-[13px] text-ink2">{info.feeds}</p>
            </div>
          )
        })}
      </div>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="mt-4 text-[14px] font-semibold text-accent hover:underline"
      >
        {open ? 'Hide the full model card' : 'Read the full model card'}
      </button>
      {open ? (
        <div className="mt-3 max-w-[80ch] text-[14.5px] leading-relaxed text-ink [&_h1]:mb-2 [&_h1]:text-lg [&_h1]:font-semibold [&_h2]:mb-2 [&_h2]:mt-4 [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc [&_p]:mb-3 [&_strong]:font-semibold">
          <Markdown>{m.data.markdown}</Markdown>
        </div>
      ) : null}
    </>
  )
}

/** Where the numbers come from: the marks, the models, and every setting explained. */
export function ModelPage() {
  const params = useHashParams()
  useEffect(() => {
    if (params.get('focus') !== 'settings') return
    const t = setTimeout(() => {
      document.getElementById('settings')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
      clearHashParams()
    }, 500)
    return () => clearTimeout(t)
  }, [params])
  return (
    <>
      <PageHeader eyebrow="Model" title="What the numbers rest on, and how to test them">
        Every number on these screens carries a small mark that says where it comes from. Below,
        each assumption is explained with its default, its allowed range and its basis, so you can
        change it and see how the city’s risk responds.
      </PageHeader>
      <Card title="How the settings shape the numbers">
        <Flow />
      </Card>
      <Card title="Where each number comes from">
        <Marks />
      </Card>
      <Card
        title="The trained models"
        subtitle="Each model passed a quality gate on data it never saw in training before the engine would use it."
      >
        <Models />
      </Card>
      <Settings />
    </>
  )
}
