import { useMemo, useState } from 'react'
import { useAssets } from '../api/hooks'
import type { BadgeKind } from '../api/types'
import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import { KIND_LABEL } from '../components/provenance'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { clock, useActivity, type ActivityEvent } from '../state/activity'
import { useSelection } from '../state/selection'
import { PageHeader } from '../pages/PrioritiesPage'
import { effectFormat } from './activityView'

const PAGE = 10

function EventSheet({ e, onClose }: { e: ActivityEvent; onClose: () => void }) {
  const { open } = useSelection()
  return (
    <>
      <div className="fixed inset-0 z-[70] bg-scrim" onClick={onClose} aria-hidden />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Event details"
        className="fixed inset-y-0 right-0 z-[80] w-[420px] max-w-full border-l border-line2 bg-surface p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <h2 className="text-xl font-semibold leading-tight tracking-tight">{e.title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="grid h-8 w-8 place-items-center rounded-r1 text-ink2 hover:bg-hover"
          >
            <Icon name="x" />
          </button>
        </div>
        {e.detail ? <p className="mt-3 text-[15px] text-ink2">{e.detail}</p> : null}
        <dl className="mt-5 text-[14px]">
          {[
            ['Time', clock(e.ts)],
            ['Status', e.status],
            ['Source', KIND_LABEL[e.source]],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between border-b border-line py-2.5">
              <dt className="text-ink3">{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
          {e.effect ? (
            <div className="flex justify-between border-b border-line py-2.5">
              <dt className="text-ink3">Value</dt>
              <dd>
                <Num n={e.effect} format={effectFormat(e)} />
              </dd>
            </div>
          ) : null}
        </dl>
        {e.assetId ? (
          <button
            type="button"
            onClick={() => {
              onClose()
              window.location.hash = '#/'
              open(e.assetId as string)
            }}
            className="mt-6 inline-flex h-10 items-center gap-2 rounded-r2 bg-accent-bg px-4 text-[14px] font-medium text-white hover:brightness-110"
          >
            Open the asset
            <Icon name="arrow" className="h-4 w-4" />
          </button>
        ) : null}
      </aside>
    </>
  )
}

/** Full activity table (reference: Image 3): count, search, filters, rows, pager. */
export function ActivityPage() {
  const { events } = useActivity()
  const assets = useAssets()
  const names = useMemo(
    () => new Map((assets.data ?? []).map((a) => [a.asset_id, a.name])),
    [assets.data],
  )
  const [q, setQ] = useState('')
  const [source, setSource] = useState<'all' | BadgeKind>('all')
  const [page, setPage] = useState(0)
  const [shown, setShown] = useState<ActivityEvent | null>(null)

  const filtered = events.filter(
    (e) =>
      (source === 'all' || e.source === source) &&
      `${e.title} ${e.detail ?? ''} ${e.assetId ?? ''}`.toLowerCase().includes(q.toLowerCase()),
  )
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE))
  const current = Math.min(page, pages - 1)
  const rows = filtered.slice(current * PAGE, current * PAGE + PAGE)

  return (
    <div>
      <PageHeader eyebrow="Activity" title="What happened in this session">
        Simulations, fixes, replays and setting changes, newest first. Nothing here is stored once
        the browser closes.
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <span className="mr-1 text-[14px] text-ink2">{filtered.length} events</span>
        <label className="flex h-9 w-72 items-center gap-2 rounded-r2 border border-line bg-surface px-3 text-ink3 focus-within:border-accent">
          <Icon name="search" />
          <span className="sr-only">Search events</span>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value)
              setPage(0)
            }}
            placeholder="Search events or asset ID"
            className="w-full bg-transparent text-[13.5px] text-ink outline-none placeholder:text-ink3"
          />
        </label>
        <span className="flex-1" />
        <label className="sr-only" htmlFor="source-filter">
          Source
        </label>
        <select
          id="source-filter"
          className="h-9 rounded-r2 border border-line bg-surface px-3 text-[13.5px]"
          value={source}
          onChange={(e) => {
            setSource(e.target.value as 'all' | BadgeKind)
            setPage(0)
          }}
        >
          <option value="all">Source: all</option>
          {(Object.keys(KIND_LABEL) as BadgeKind[]).map((k) => (
            <option key={k} value={k}>{`Source: ${KIND_LABEL[k]}`}</option>
          ))}
        </select>
      </div>
      <table className="w-full overflow-hidden rounded-r3 border border-line bg-surface text-[14px]">
        <thead>
          <tr className="border-b border-line2 text-left text-[13px] text-ink3">
            {['Time', 'Event', 'Asset', 'Source', 'Value', 'Status', ''].map((h) => (
              <th key={h} className="px-4 py-3 font-normal">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={7} className="px-4 py-10 text-center text-ink3">
                No events yet. Apply a fix, run a replay or switch scenario to add some.
              </td>
            </tr>
          ) : null}
          {rows.map((e) => (
            <tr
              key={e.id}
              data-testid="activity-row"
              className="h-[54px] cursor-pointer border-b border-line last:border-0 hover:bg-hover"
              onClick={() => setShown(e)}
            >
              <td className="px-4 font-medium">{clock(e.ts)}</td>
              <td className="px-4">{e.title}</td>
              <td className="px-4 text-accent">
                {e.assetId ? (names.get(e.assetId) ?? e.assetId) : ''}
              </td>
              <td className="px-4">
                <span className="inline-flex items-center gap-1 text-ink2">
                  <ProvenanceMark badge={{ kind: e.source, detail: 'Source of this event' }} />
                  {KIND_LABEL[e.source]}
                </span>
              </td>
              <td className="px-4">
                {e.effect ? (
                  <Num n={e.effect} format={effectFormat(e)} />
                ) : (
                  <span className="text-ink3">—</span>
                )}
              </td>
              <td className="px-4">{e.status}</td>
              <td className="px-4">
                <button
                  type="button"
                  aria-label={`View ${e.title}`}
                  className="grid h-8 w-8 place-items-center rounded-r1 text-ink3 hover:bg-hover hover:text-ink"
                  onClick={(ev) => {
                    ev.stopPropagation()
                    setShown(e)
                  }}
                >
                  <Icon name="eye" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <nav className="mt-5 flex items-center justify-center gap-1" aria-label="Pages">
        <button
          type="button"
          aria-label="Previous page"
          disabled={current === 0}
          onClick={() => setPage(current - 1)}
          className="grid h-8 w-8 place-items-center rounded-r1 text-ink2 hover:bg-hover disabled:opacity-30"
        >
          <Icon name="chevl" className="h-4 w-4" />
        </button>
        {Array.from({ length: pages }, (_, i) => (
          <button
            key={i}
            type="button"
            onClick={() => setPage(i)}
            aria-current={i === current ? 'page' : undefined}
            className={`h-8 min-w-8 rounded-r1 px-2 text-[13.5px] ${
              i === current ? 'bg-accent-bg font-medium text-white' : 'text-ink2 hover:bg-hover'
            }`}
          >
            {i + 1}
          </button>
        ))}
        <button
          type="button"
          aria-label="Next page"
          disabled={current >= pages - 1}
          onClick={() => setPage(current + 1)}
          className="grid h-8 w-8 place-items-center rounded-r1 text-ink2 hover:bg-hover disabled:opacity-30"
        >
          <Icon name="chevr" className="h-4 w-4" />
        </button>
      </nav>
      {shown ? <EventSheet e={shown} onClose={() => setShown(null)} /> : null}
    </div>
  )
}
