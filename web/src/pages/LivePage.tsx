import { useEffect, useMemo, useRef, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from 'recharts'
import { api, describeError } from '../api/client'
import { useAsset, useAssets, useReplaySources, useTimeline } from '../api/hooks'
import { useReplayStream } from '../api/sse'
import type { Num as ApiNum, TimelinePoint } from '../api/types'
import { Glyph } from '../city/SimPanel'
import { countNum, fmtCount } from '../city/story'
import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { fmtPct, fmtPhe, fmtProbFine, fmtUrgency, SECTOR_LABEL } from '../format'
import { useTokens } from '../graph/tokens'
import { LabAttack } from '../panels/LabAttack'
import { useActivity } from '../state/activity'
import { useSelection } from '../state/selection'
import { clearHashParams, useHashParams } from '../useHashParams'
import { Card, PageHeader } from './PrioritiesPage'

type Source = 'hai' | 'msu'

const DATASETS: { id: Source; title: string; body: string; license: string }[] = [
  {
    id: 'hai',
    title: 'Water treatment plant',
    body: 'HAI industrial control testbed: process sensor readings with labelled attacks.',
    license: 'HAI dataset, CC BY-SA 4.0',
  },
  {
    id: 'msu',
    title: 'Power grid relay',
    body: 'MSU / ORNL power-system dataset: phasor measurements with labelled attacks.',
    license: 'MSU / ORNL power system dataset',
  },
]
const LEVEL = { baseline: 'Normal', elevated: 'Elevated', high: 'High' } as const
const WINDOW = 240 // readings kept on the charts while a replay runs

interface Row {
  i: number
  ts: string
  score: number
  p: number
  attack: boolean
  scoreNum: ApiNum
  pNum: ApiNum
  lrNum: ApiNum
}

interface Detection {
  key: string
  ts: string
  kind: 'model' | 'label'
  point: TimelinePoint
}

const fmtScore = (v: number) => v.toFixed(2)
const fmtLr = (v: number) => `${v.toFixed(1)}×`
const fmtTime = (ts: string) => ts.slice(11, 19) || ts

function Tip({ active, payload }: TooltipProps<number, string>) {
  const r = active ? (payload?.[0]?.payload as Row | undefined) : undefined
  if (!r) return null
  return (
    <div className="rounded-r2 border border-line2 bg-surface2 px-3 py-2 text-[13px] text-ink shadow-lg">
      <p className="font-semibold">
        {fmtTime(r.ts)}
        {r.attack ? <span className="ml-2 text-crit">labelled attack</span> : null}
      </p>
      <p>
        Model score <Num n={r.scoreNum} format={fmtScore} />
      </p>
      <p>
        Evidence <Num n={r.lrNum} format={fmtLr} />
      </p>
      <p>
        Chance of compromise <Num n={r.pNum} format={fmtProbFine} />
      </p>
    </div>
  )
}

/** Contiguous runs of labelled-attack readings, for the shaded bands. */
function attackRuns(rows: Row[]): [number, number][] {
  const runs: [number, number][] = []
  let start: number | null = null
  rows.forEach((r, k) => {
    if (r.attack && start === null) start = r.i
    if ((!r.attack || k === rows.length - 1) && start !== null) {
      runs.push([start, r.attack ? r.i : rows[k - 1].i])
      start = null
    }
  })
  return runs
}

/** Two charts on one time axis with a shared cursor: what the model saw, what the engine did. */
function Readings({ rows, normal }: { rows: Row[]; normal: ApiNum | null }) {
  const tokens = useTokens()
  const runs = attackRuns(rows)
  const margin = { top: 8, right: 16, bottom: 0, left: 8 }
  const axis = (show: boolean) => (
    <XAxis
      dataKey="i"
      type="number"
      domain={['dataMin', 'dataMax']}
      hide={!show}
      tickFormatter={(i: number) => fmtTime(rows.find((r) => r.i === i)?.ts ?? '')}
      stroke={tokens.ink2}
      tickLine={false}
      fontSize={12}
    />
  )
  const bands = runs.map(([a, b]) => (
    <ReferenceArea
      key={`${a}-${b}`}
      x1={a}
      x2={b}
      fill={tokens.risk}
      fillOpacity={0.16}
      stroke="none"
    />
  ))
  return (
    <div>
      <p className="text-[14px] font-semibold">What the model sees: anomaly score per reading</p>
      <div style={{ height: 170 }}>
        <ResponsiveContainer
          width="100%"
          height="100%"
          initialDimension={{ width: 700, height: 170 }}
        >
          <LineChart data={rows} margin={margin} syncId="live">
            <CartesianGrid stroke={tokens.line} vertical={false} />
            {bands}
            {axis(false)}
            <YAxis
              stroke={tokens.ink2}
              tickLine={false}
              axisLine={false}
              width={52}
              fontSize={12}
              tickFormatter={fmtScore}
              domain={['auto', 'auto']}
            />
            <Tooltip content={<Tip />} cursor={{ stroke: tokens.ink2 }} />
            <Line
              dataKey="score"
              stroke={tokens.accent}
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-4 text-[14px] font-semibold">
        What the risk engine does: the asset’s chance of compromise
      </p>
      <div style={{ height: 190 }}>
        <ResponsiveContainer
          width="100%"
          height="100%"
          initialDimension={{ width: 700, height: 190 }}
        >
          <LineChart data={rows} margin={margin} syncId="live">
            <CartesianGrid stroke={tokens.line} vertical={false} />
            {bands}
            {axis(true)}
            <YAxis
              stroke={tokens.ink2}
              tickLine={false}
              axisLine={false}
              width={52}
              fontSize={12}
              tickFormatter={fmtProbFine}
              domain={[0, 'auto']}
            />
            <Tooltip content={<Tip />} cursor={{ stroke: tokens.ink2 }} />
            {normal ? (
              <ReferenceLine
                y={normal.value}
                stroke={tokens.ink2}
                strokeDasharray="4 4"
                label={{
                  value: 'Normal level',
                  fill: tokens.ink,
                  fontSize: 12,
                  position: 'insideTopLeft',
                }}
              />
            ) : null}
            <Line
              dataKey="p"
              stroke={tokens.risk}
              strokeWidth={2.2}
              dot={false}
              isAnimationActive={false}
              type="stepAfter"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-ink2">
        <span className="flex items-center gap-1.5">
          <span className="h-0.5 w-4 bg-accent" /> Model score
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-0.5 w-4 bg-risk" /> Chance of compromise
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-3 w-4 bg-risk/20" /> The dataset labels these readings as an attack
        </span>
      </p>
    </div>
  )
}

/** The current state in words: ready, normal, abnormal readings, labelled attack, finished. */
function Banner({
  running,
  last,
  asset,
  count,
}: {
  running: boolean
  last: TimelinePoint | undefined
  asset: string
  count: number
}) {
  const alarm = !!last && (last.lr.value > 1 || last.attack)
  const tone = !last
    ? 'border-line2 bg-surface'
    : alarm
      ? 'border-crit/60 bg-crit/10'
      : 'border-good/50 bg-good/10'
  const dot = !last ? 'bg-ink2' : alarm ? 'bg-crit' : 'bg-good'
  const title = !last
    ? 'Ready to replay'
    : !running
      ? 'Replay finished'
      : alarm
        ? `Abnormal readings at ${asset}`
        : `Readings at ${asset} look normal`
  return (
    <div
      className={`mb-6 rounded-r3 border p-5 ${tone}`}
      data-testid="live-banner"
      aria-live="polite"
    >
      <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
        <p className="flex items-center gap-3 text-[21px] font-semibold">
          <span
            className={`h-3 w-3 rounded-full ${dot} ${running ? 'animate-pulse' : ''}`}
            aria-hidden
          />
          {title}
        </p>
        {last ? (
          <div className="flex flex-wrap gap-x-8 gap-y-2 text-[15px]">
            <span>
              Chance of compromise{' '}
              <span className="font-semibold">
                <Num n={last.p_after} format={fmtProbFine} />
              </span>
            </span>
            <span>
              Normal level <Num n={last.p_before} format={fmtProbFine} />
            </span>
            <span>
              Evidence <Num n={last.lr} format={fmtLr} />
            </span>
            {!running ? (
              <span>
                Model detections{' '}
                <Num
                  n={countNum(
                    count,
                    'Readings where the model evidence turned above neutral (from /replay/stream)',
                  )}
                  format={fmtCount}
                />
              </span>
            ) : null}
          </div>
        ) : (
          <p className="text-[15px] text-ink2">
            Pick a dataset and start. Readings stream at the speed you choose and each one is scored
            as it arrives.
          </p>
        )}
        {last?.attack && running ? (
          <span className="rounded-full bg-crit px-3 py-1 text-[13px] font-semibold text-white">
            The dataset labels this reading as an attack
          </span>
        ) : null}
      </div>
    </div>
  )
}

function Detections({ items, asset }: { items: Detection[]; asset: string }) {
  return (
    <Card title="Detections" subtitle={`Newest first, for ${asset}.`}>
      {items.length ? (
        <ol className="divide-y divide-line" data-testid="detections">
          {items.slice(0, 5).map((d) => (
            <li key={d.key} className="flex items-start gap-2.5 py-2.5 text-[14px]">
              <span
                className={`mt-1.5 h-2.5 w-2.5 flex-none rounded-full ${d.kind === 'label' ? 'bg-crit' : 'bg-warn'}`}
                aria-hidden
              />
              <div className="min-w-0">
                <p>
                  <span className="font-semibold">{fmtTime(d.ts)}</span>{' '}
                  {d.kind === 'label'
                    ? 'Attack labelled in the data'
                    : 'Model flags abnormal readings'}
                </p>
                <p className="text-ink2">
                  Evidence <Num n={d.point.lr} format={fmtLr} /> · chance{' '}
                  <Num n={d.point.p_after} format={fmtProbFine} />
                </p>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-[14px] text-ink2">
          Nothing yet. Detections appear here as the replay runs.
        </p>
      )}
    </Card>
  )
}

function AtStake({ id }: { id: string | null }) {
  const asset = useAsset(id)
  const { open } = useSelection()
  const a = asset.data
  return (
    <Card title="If this asset is taken over" subtitle="Why these readings matter for the city.">
      {a ? (
        <div className="space-y-3 text-[14.5px]">
          <p className="flex items-center gap-2 text-[16px] font-semibold">
            <Glyph sector={a.sector} /> {a.name}
          </p>
          <p>
            Securing it removes{' '}
            <span className="font-semibold">
              <Num n={a.G_share} format={(v) => fmtPct(v, 1)} />
            </span>{' '}
            of city risk. Fix within {fmtUrgency(a.urgency)}.
          </p>
          {a.why.impact_by_sector.length ? (
            <div>
              <p className="font-semibold">Losing it alone costs, within 24 hours:</p>
              <ul className="mt-1 space-y-1">
                {a.why.impact_by_sector.map((s) => (
                  <li key={s.sector} className="flex justify-between gap-3">
                    <span>{SECTOR_LABEL[s.sector]}</span>
                    <Num n={s.impact} format={fmtPhe} unit="PHE" />
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <button
            type="button"
            onClick={() => open(a.asset_id)}
            className="font-semibold text-accent hover:underline"
          >
            Open the full brief
          </button>
        </div>
      ) : (
        <p className="text-ink2">
          {asset.isLoading ? 'Loading…' : 'Pick a dataset to see its asset.'}
        </p>
      )}
    </Card>
  )
}

/**
 * Live detection: recorded attack data from real industrial testbeds streams through the anomaly
 * model; each reading updates the target asset's chance of compromise and the city's threat level
 * (GET /api/replay/stream). The browser shows the API's values; it computes none.
 */
export function LivePage() {
  const sources = useReplaySources()
  const assets = useAssets()
  const timeline = useTimeline()
  const { log } = useActivity()
  const [source, setSource] = useState<Source>('hai')
  const [speed, setSpeed] = useState(300)
  const [replayId, setReplayId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const stream = useReplayStream(replayId)
  const logged = useRef<string | null>(null)

  const targets = (sources.data?.targets ?? {}) as Record<string, string>
  const target = targets[source] ?? null
  const nameOf = (id: string | null) =>
    assets.data?.find((a) => a.asset_id === id)?.name ?? id ?? ''

  const points: TimelinePoint[] = stream.points
  const rows: Row[] = useMemo(
    () =>
      points.slice(-WINDOW).map((p, k) => ({
        i: points.length - Math.min(points.length, WINDOW) + k,
        ts: p.ts,
        score: p.score.value,
        p: p.p_after.value,
        attack: p.attack,
        scoreNum: p.score,
        pNum: p.p_after,
        lrNum: p.lr,
      })),
    [points],
  )
  // Detections: where the evidence turns above neutral, and where a labelled attack begins.
  const detections: Detection[] = useMemo(() => {
    const out: Detection[] = []
    points.forEach((p, i) => {
      const prev = points[i - 1]
      if (p.lr.value > 1 && (!prev || prev.lr.value <= 1))
        out.push({ key: `m${i}`, ts: p.ts, kind: 'model', point: p })
      if (p.attack && (!prev || !prev.attack))
        out.push({ key: `l${i}`, ts: p.ts, kind: 'label', point: p })
    })
    return out.reverse()
  }, [points])
  const last = points[points.length - 1]
  const running = stream.running
  const modelHits = detections.filter((d) => d.kind === 'model').length

  const finished = !!replayId && !running && points.length > 0
  useEffect(() => {
    if (!finished || logged.current === replayId) return
    logged.current = replayId
    log({
      kind: 'replay',
      title: `Live replay finished: ${DATASETS.find((d) => d.id === source)?.title}`,
      detail: `Evidence fed into ${nameOf(target)}`,
      source: 'MODEL',
      assetId: target ?? undefined,
      status: 'Done',
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per finished replay
  }, [finished])

  async function start(src: Source = source) {
    setError(null)
    try {
      const r = await api.replayStart({ source: src, speed })
      setReplayId(r.replay_id)
    } catch (e) {
      setError(describeError(e, 'The replay could not start'))
    }
  }
  async function stop() {
    if (replayId) await api.replayStop(replayId).catch(() => undefined)
    setReplayId(null)
  }

  // Deep links from the Start screen: `?source=hai|msu&start=1`.
  const params = useHashParams()
  const handled = useRef('')
  useEffect(() => {
    const key = params.toString()
    if (!key || handled.current === key || !sources.data) return
    handled.current = key
    const src = params.get('source')
    const pick: Source = src === 'msu' || src === 'hai' ? src : source
    setSource(pick)
    if (params.get('start') === '1' && !running) void start(pick)
    clearHashParams()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- act once per link
  }, [params, sources.data])

  return (
    <>
      <PageHeader eyebrow="Live detection" title="Watch the city react to a real attack">
        Recorded sensor data from real industrial testbeds streams through our anomaly model. When
        the model sees something wrong, the affected asset’s chance of compromise rises and the risk
        engine re-scores the city, reading by reading.
      </PageHeader>

      <section className="mb-4 flex flex-wrap items-stretch gap-3" aria-label="Replay controls">
        <div className="flex flex-1 gap-3" role="radiogroup" aria-label="Replay data">
          {DATASETS.map((d) => {
            const on = source === d.id
            return (
              <button
                key={d.id}
                type="button"
                role="radio"
                aria-checked={on}
                disabled={running}
                onClick={() => setSource(d.id)}
                className={`min-w-0 flex-1 rounded-r3 border p-4 text-left transition-colors ${on ? 'border-accent bg-accent/10' : 'border-line2 bg-surface hover:bg-hover'} disabled:opacity-70`}
              >
                <p className="text-[15.5px] font-semibold">{d.title}</p>
                <p className="mt-0.5 text-[13.5px] leading-snug text-ink2">{d.body}</p>
                <p className="mt-1.5 text-[13px] text-ink2">
                  Feeds{' '}
                  <span className="font-semibold text-ink">{nameOf(targets[d.id] ?? null)}</span> ·{' '}
                  {d.license}
                </p>
              </button>
            )
          })}
        </div>
        <div className="flex w-[230px] flex-col justify-between gap-2 rounded-r3 border border-line2 bg-surface p-4">
          <label className="text-[13px] font-semibold text-ink2" htmlFor="replay-speed">
            Replay speed
          </label>
          <select
            id="replay-speed"
            value={speed}
            disabled={running}
            onChange={(e) => setSpeed(Number(e.target.value))}
            className="h-10 rounded-r2 border border-line2 bg-surface2 px-3 text-[14px]"
          >
            {[50, 100, 300].map((s) => (
              <option key={s} value={s}>{`${s}× real time`}</option>
            ))}
          </select>
          {running ? (
            <button
              type="button"
              onClick={stop}
              className="h-10 rounded-r2 border border-line2 text-[14.5px] font-semibold hover:bg-hover"
            >
              Stop
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void start()}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-r2 bg-accent-bg text-[14.5px] font-semibold text-white hover:brightness-110"
            >
              <Icon name="play" />
              {points.length ? 'Replay again' : 'Start the replay'}
            </button>
          )}
        </div>
      </section>
      {error ? (
        <p role="alert" className="mb-4 text-[14px] text-crit">
          {error}
        </p>
      ) : null}

      <Banner running={running} last={last} asset={nameOf(target)} count={modelHits} />

      <div className="grid grid-cols-[minmax(0,1fr)_360px] gap-6">
        <Card
          title="Readings and their effect"
          subtitle="Hover to read any moment on both charts at once."
        >
          {rows.length ? (
            <Readings rows={rows} normal={last?.p_before ?? null} />
          ) : (
            <p className="rounded-r2 border border-dashed border-line2 p-10 text-center text-[15px] text-ink2">
              Start the replay to see the model’s readings and the asset’s chance of compromise move
              together.
            </p>
          )}
          <p className="mt-4 text-[14px] text-ink">
            City threat level now:{' '}
            <span className="font-semibold">
              {LEVEL[last?.threat_level ?? timeline.data?.threat_level ?? 'baseline']}
            </span>
            <ProvenanceMark
              badge={{
                kind: 'ASSUMPTION',
                detail: 'threat_level_ratios: elevated at 1.1 x baseline, high at 1.3 x',
              }}
            />
          </p>
        </Card>
        <div>
          <Detections items={detections} asset={nameOf(target)} />
          <AtStake id={target} />
        </div>
      </div>

      <Card
        id="lab"
        title="Recorded lab attack"
        subtitle="A scripted attack on a toy controller, recorded once and replayed here. Not live."
      >
        <LabAttack />
      </Card>
    </>
  )
}
