import { useState } from 'react'
import Markdown from 'react-markdown'
import { useAssumptions, useModelCard, usePutAssumptions, useResetAssumptions } from '../api/hooks'
import type { AssumptionItem, BadgeKind } from '../api/types'
import { Num } from '../components/Num'
import { KIND_HELP, KIND_LABEL } from '../components/provenance'
import { useActivity } from '../state/activity'
import { Card, PageHeader } from './PrioritiesPage'

const fmtAssumption = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(2))

function Slider({ item, label }: { item: AssumptionItem; label?: string }) {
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
            title: `Setting changed: ${label ?? item.key}`,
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
      aria-label={`Set ${label ?? item.key}`}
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

const MODEL_NAME: Record<string, { title: string; body: string }> = {
  cve_xgb: {
    title: 'Exploit likelihood',
    body: 'Predicts which published flaws attackers will use, for CVEs without a public exploit score.',
  },
  hai_if: {
    title: 'Water-plant anomaly detector',
    body: 'Flags unusual sensor readings in the water treatment process (HAI testbed).',
  },
  msu_rf: {
    title: 'Grid-relay attack classifier',
    body: 'Recognises attack patterns in power-grid phasor measurements (MSU / ORNL).',
  },
}

/** Plain-language names for the settings a user can change, grouped by the question they answer. */
const GROUPS: { title: string; hint: string; keys: Record<string, string> }[] = [
  {
    title: 'How likely an attack succeeds',
    hint: 'Minimum chances for known weaknesses, and how much endpoint protection helps.',
    keys: {
      kev_floor: 'Flaw on the CISA exploited list',
      kev_ransomware_floor: 'Exploited flaw used by ransomware',
      'weakness_floor.default_creds': 'Default admin password',
      'weakness_floor.snmp_misconfig': 'Network management left open',
      'weakness_floor.remote_access_unrestricted': 'Open remote access',
      'weakness_floor.shared_vendor_creds': 'Shared vendor login',
      edr_factor: 'Chance left with endpoint protection',
    },
  },
  {
    title: 'Where attackers can start',
    hint: 'Chance an attacker can even try an asset, by how exposed it is.',
    keys: {
      'entry_weight.internet': 'Exposed to the internet',
      'entry_weight.vendor': 'Open to outside vendors',
      'entry_weight.corp_it': 'Inside the IT network',
      'entry_weight.ot': 'Inside the control network',
    },
  },
  {
    title: 'How far they can move',
    hint: 'Chance of crossing a link, by how the link is protected.',
    keys: {
      'seg_base.flat': 'Flat link (no segmentation)',
      'seg_base.vlan': 'Separate network segment',
      'seg_base.firewalled': 'Firewall on the link',
      'seg_base.unidirectional': 'One-way gateway',
      mfa_factor: 'Chance left with multi-factor sign-in',
      monitored_factor: 'Chance left when the link is monitored',
    },
  },
  {
    title: 'How losses are counted',
    hint: 'Weights that turn lost services into person-hours.',
    keys: {
      life_safety_multiplier: 'Extra weight for life-safety services',
      icu_weight: 'Person-hours per ICU bed-hour',
      econ_weight: 'Person-hours per transaction-hour',
    },
  },
  {
    title: 'Planning and alerts',
    hint: 'The work budget, the OT patching rule and when the threat level rises.',
    keys: {
      'planner.budget_hours': 'Hours of work in the plan',
      'planner.ot_patch_window_max_days': 'Longest patch window allowed for control devices (days)',
      'urgency_bands.h24': 'Share of assets to fix within 24 h',
      'urgency_bands.d7': 'Share of assets to fix within 7 days',
      'threat_level_ratios.elevated': 'Risk above normal that means elevated',
      'threat_level_ratios.high': 'Risk above normal that means high',
    },
  },
]
const NAMED = new Set(GROUPS.flatMap((g) => Object.keys(g.keys)))

const ORDER: BadgeKind[] = ['FEED', 'MODEL', 'GRAPH', 'ASSUMPTION', 'SYNTHETIC']

function Marks() {
  return (
    <ul className="grid grid-cols-5 gap-3">
      {ORDER.map((k) => (
        <li key={k} className="rounded-r2 border border-line bg-surface2 p-3">
          <p className="flex items-center gap-1 text-[13.5px] font-semibold">
            <i className="mark" data-badge={k} aria-hidden />
            {KIND_LABEL[k]}
          </p>
          <p className="mt-1 text-[12.5px] leading-snug text-ink2">{KIND_HELP[k]}</p>
        </li>
      ))}
    </ul>
  )
}

function Models() {
  const m = useModelCard()
  const [open, setOpen] = useState(false)
  if (!m.data)
    return (
      <p className="text-ink3">
        {m.isLoading ? 'Loading the models…' : 'The model card is not available.'}
      </p>
    )
  return (
    <>
      <div className="grid grid-cols-3 gap-4">
        {m.data.metrics.map((x) => {
          const info = MODEL_NAME[x.model] ?? { title: x.model, body: '' }
          return (
            <div
              key={`${x.model}-${x.metric}`}
              className="rounded-r2 border border-line bg-surface2 p-4"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="text-[14.5px] font-semibold">{info.title}</p>
                <span
                  className={`rounded-full px-2 py-0.5 text-[11.5px] font-semibold ${x.gate_passed ? 'bg-good/15 text-good' : 'bg-crit/15 text-crit'}`}
                >
                  {x.gate_passed ? 'Gate passed' : 'Gate failed'}
                </span>
              </div>
              <p className="mt-1 text-[13px] leading-snug text-ink2">{info.body}</p>
              <p className="mt-3 text-[24px] font-semibold leading-none">
                <Num n={x.value} format={(v) => v.toFixed(2)} />
              </p>
              <p className="mt-1 text-[12.5px] text-ink3">
                {x.metric} on held-out data ({x.split})
              </p>
            </div>
          )
        })}
      </div>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="mt-4 text-[13.5px] font-medium text-accent hover:underline"
      >
        {open ? 'Hide the full model card' : 'Read the full model card'}
      </button>
      {open ? (
        <div className="mt-3 max-w-[80ch] text-[14px] leading-relaxed text-ink2 [&_h1]:mb-2 [&_h1]:text-lg [&_h1]:font-semibold [&_h1]:text-ink [&_h2]:mb-2 [&_h2]:mt-4 [&_h2]:font-semibold [&_h2]:text-ink [&_li]:ml-5 [&_li]:list-disc [&_p]:mb-3 [&_strong]:font-medium [&_strong]:text-ink">
          <Markdown>{m.data.markdown}</Markdown>
        </div>
      ) : null}
    </>
  )
}

function Row({ item, label }: { item: AssumptionItem; label: string }) {
  return (
    <li
      className="grid grid-cols-[minmax(0,1fr)_88px_180px] items-center gap-4 py-2.5"
      title={item.key}
    >
      <span className="text-[14px]">
        {label}
        {item.overridden ? (
          <span className="ml-2 rounded-full bg-warn/15 px-2 py-0.5 text-[11.5px] font-semibold text-warn">
            changed
          </span>
        ) : null}
      </span>
      <span className="text-right text-[14px] font-medium">
        <Num n={item.value} format={fmtAssumption} />
      </span>
      {item.editable && item.min && item.max ? (
        <Slider item={item} label={label} />
      ) : (
        <span className="text-[13px] text-ink3">Fixed</span>
      )}
    </li>
  )
}

function Settings() {
  const a = useAssumptions()
  const reset = useResetAssumptions()
  const { log } = useActivity()
  const [advanced, setAdvanced] = useState(false)
  if (!a.data)
    return (
      <p className="text-ink3">
        {a.isLoading ? 'Loading the settings…' : 'The settings are not available.'}
      </p>
    )
  const byKey = new Map(a.data.items.map((it) => [it.key, it]))
  const rest = a.data.items.filter((it) => !NAMED.has(it.key))
  return (
    <>
      {a.data.overridden.length ? (
        <div className="mb-4 flex items-center justify-between rounded-r2 border border-warn/40 bg-warn/10 px-4 py-2.5 text-[13.5px]">
          <span>
            You changed some settings. Every number on every screen now uses them, for this session
            only.
          </span>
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
            className="font-semibold text-accent hover:underline"
          >
            Reset all
          </button>
        </div>
      ) : null}
      <div className="grid grid-cols-2 gap-x-10 gap-y-6">
        {GROUPS.map((g) => (
          <div key={g.title}>
            <h3 className="text-[15px] font-semibold">{g.title}</h3>
            <p className="text-[13px] text-ink3">{g.hint}</p>
            <ul className="mt-2 divide-y divide-line">
              {Object.entries(g.keys).map(([key, label]) => {
                const it = byKey.get(key)
                return it ? <Row key={key} item={it} label={label} /> : null
              })}
            </ul>
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={() => setAdvanced((v) => !v)}
        className="mt-6 text-[13.5px] font-medium text-accent hover:underline"
      >
        {advanced ? 'Hide engine settings' : 'Show engine settings'}
      </button>
      {advanced ? (
        <ul className="mt-2 max-w-[760px] divide-y divide-line">
          {rest.map((it) => (
            <Row key={it.key} item={it} label={it.key} />
          ))}
        </ul>
      ) : null}
    </>
  )
}

/** Where the numbers come from: the provenance marks, the trained models, and the settings. */
export function ModelPage() {
  return (
    <>
      <PageHeader eyebrow="Model" title="What the numbers rest on">
        Every number on these screens carries a small mark that says where it comes from. Change a
        setting below to see how sensitive the results are; changes apply to your session only and
        never touch the settings file.
      </PageHeader>
      <Card title="Where each number comes from">
        <Marks />
      </Card>
      <Card
        title="The trained models"
        subtitle="Each model had to pass a quality gate on data it never saw in training before the engine would use it."
      >
        <Models />
      </Card>
      <Card title="Settings you can change">
        <Settings />
      </Card>
    </>
  )
}
