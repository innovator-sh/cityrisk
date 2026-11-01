import { useState } from 'react'
import { useCompliance, useIncidentDraft } from '../api/hooks'
import type { components } from '../api/types.gen'
import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import { ACTION_LABEL, fmtHours } from '../format'

type Ref = components['schemas']['TaggedRefOut']

const TOPIC_LABEL: Record<string, string> = {
  asset_inventory: 'Asset inventory',
  vendor: 'Vendor and supply chain',
  incident_draft: 'Incident reporting (power sector)',
}
const FIELD_LABEL: Record<string, string> = {
  asset: 'Affected asset',
  sector: 'Sector',
  suspected_vector: 'Suspected way in',
  affected_services: 'Services affected',
  first_observed: 'First observed',
}

function RefItem({ r }: { r: Ref }) {
  return (
    <li className="py-2">
      <p className="text-[13.5px] font-medium">
        {r.url ? (
          <a
            href={r.url}
            target="_blank"
            rel="noreferrer"
            className="hover:text-accent hover:underline"
          >
            {r.ref}
          </a>
        ) : (
          r.ref
        )}
        {r.tag ? (
          <span className="ml-2 rounded-full bg-warn/15 px-2 py-0.5 text-[11px] font-semibold text-warn">
            Unverified
          </span>
        ) : null}
      </p>
      {r.title || r.note ? (
        <p className="text-[12.5px] text-ink3">{[r.title, r.note].filter(Boolean).join(' · ')}</p>
      ) : null}
    </li>
  )
}

/** Guidance that applies to the asset (config/controls.json only) and the pre-filled report. */
export function Compliance({ id }: { id: string }) {
  const refs = useCompliance(id)
  const draft = useIncidentDraft(id)
  const [copied, setCopied] = useState(false)
  const d = draft.data

  const copy = () => {
    if (!d) return
    const lines = Object.entries(d.fields).map(
      ([k, v]) => `${FIELD_LABEL[k] ?? k}: ${v ?? 'not observed yet'}`,
    )
    void navigator.clipboard
      ?.writeText([`Cyber incident report (draft)`, ...lines, '', d.footer].join('\n'))
      .then(() => {
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      })
  }

  return (
    <div className="space-y-6">
      <section
        className="rounded-r2 border border-line2 bg-surface2 p-4"
        data-testid="incident-draft"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-[15px] font-semibold">Incident report, pre-filled</h3>
            {d ? (
              <p className="mt-0.5 text-[13px] text-ink2">
                Report to CERT-In within{' '}
                <Num n={d.clock.reporting_window_hours} format={fmtHours} />
                {d.clock.sabotage_window_hours ? (
                  <>
                    {' '}
                    (cyber sabotage of the grid:{' '}
                    <Num n={d.clock.sabotage_window_hours} format={fmtHours} />)
                  </>
                ) : null}
                .
              </p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={copy}
            disabled={!d}
            className="inline-flex flex-none items-center gap-1.5 rounded-r1 border border-line2 px-2.5 py-1.5 text-[12.5px] font-medium hover:bg-hover disabled:opacity-50"
          >
            <Icon name="doc" className="h-4 w-4" />
            {copied ? 'Copied' : 'Copy draft'}
          </button>
        </div>
        {draft.isLoading ? <p className="mt-3 text-ink3">Preparing the draft…</p> : null}
        {d ? (
          <>
            <dl className="mt-3">
              {Object.entries(d.fields).map(([k, v]) => (
                <div
                  key={k}
                  className="grid grid-cols-[130px_minmax(0,1fr)] gap-3 border-t border-line py-2 text-[13.5px]"
                >
                  <dt className="text-ink3">{FIELD_LABEL[k] ?? k}</dt>
                  <dd>{v ?? <span className="text-ink3">Not observed yet</span>}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-[12px] text-ink3">{d.footer}</p>
          </>
        ) : null}
      </section>

      <section>
        <h3 className="text-[15px] font-semibold">Guidance that applies</h3>
        <p className="text-[13px] text-ink3">
          From the curated controls list; nothing is generated.
        </p>
        {refs.isLoading ? <p className="mt-3 text-ink3">Loading…</p> : null}
        <div className="mt-2 space-y-3">
          {refs.data?.groups.map((g) => (
            <div key={`${g.kind}-${g.key}`}>
              <p className="text-[12px] font-semibold uppercase tracking-[0.06em] text-ink3">
                {g.kind === 'action'
                  ? (ACTION_LABEL[g.key] ?? g.key)
                  : (TOPIC_LABEL[g.key] ?? g.key)}
              </p>
              <ul className="divide-y divide-line">
                {g.refs.map((r) => (
                  <RefItem key={`${g.key}-${r.ref}`} r={r} />
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
