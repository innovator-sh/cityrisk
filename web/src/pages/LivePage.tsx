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
import { useAssets, useReplaySources, useTimeline } from '../api/hooks'
import { useReplayStream } from '../api/sse'
import type { Num as ApiNum, ReplaySource, TimelinePoint } from '../api/types'
import { CityMap, type AssetState } from '../city/CityMap'
import { useCityData } from '../city/useCityData'
import { Icon } from '../components/Icon'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { fmtProbFine } from '../format'
import { useTokens } from '../graph/tokens'
import { useActivity } from '../state/activity'
import { PageHeader } from './PrioritiesPage'

const DATASETS: {
  id: Exclude<ReplaySource, 'synthetic'>
  title: string
  body: string
  license: string
}[] = [
  {
    id: 'hai',
    title: 'Water treatment plant',
    body: 'Sensor readings from the HAI industrial control testbed, with labelled attacks.',
    license: 'HAI dataset, CC BY-SA 4.0',
  },
  {
    id: 'msu',
    title: 'Power grid relay',
    body: 'Phasor measurements from the MSU / ORNL power-system dataset, with labelled attacks.',
    license: 'MSU / ORNL power system dataset',
  },
]
const LEVEL = { baseline: 'Normal', elevated: 'Elevated', high: 'High' } as const
const WINDOW = 240 // ticks kept on the charts while a replay runs

interface Row {
  i: number
  ts: string
  score: number
  p: number
  attack: boolean
  scoreNum: ApiNum
  pNum: ApiNum
}

const fmtScore = (v: number) => v.toFixed(2)
const fmtLr = (v: number) => `${v.toFixed(1)}×`
const fmtTime = (ts: string) => ts.slice(11, 19)

function Tip({ active, payload }: TooltipProps<number, string>) {
  const r = active ? (payload?.[0]?.payload as Row | undefined) : undefined
  if (!r) return null
  return (
    <div className="rounded-r2 border border-line2 bg-surface2 px-3 py-2 text-[13px] shadow-lg">
      <p className="text-ink3">
        {fmtTime(r.ts)}
        {r.attack ? <span className="ml-2 font-medium text-crit">labelled attack</span> : null}
      </p>
      <p>
        Anomaly score <Num n={r.scoreNum} format={fmtScore} />
      </p>
      <p>
        Chance of compromise <Num n={r.pNum} format={fmtProbFine} />
      </p>
    </div>
  )
}

/** Contiguous runs of labelled-attack ticks, for the shaded bands. */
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

function Charts({ rows, normal }: { rows: Row[]; normal: ApiNum | null }) {
  const tokens = useTokens()
  const runs = attackRuns(rows)
  const common = { margin: { top: 10, right: 16, bottom: 4, left: 4 } }
  const xAxis = (
    <XAxis
      dataKey="i"
      type="number"
      domain={['dataMin', 'dataMax']}
      tickFormatter={(i: number) => fmtTime(rows.find((r) => r.i === i)?.ts ?? '')}
      stroke={tokens.ink3}
      tickLine={false}
      fontSize={12}
    />
  )
  return (
    <div className="grid grid-cols-2 gap-6">
      <section className="rounded-r3 border border-line bg-surface p-5">
        <h3 className="text-[15px] font-semibold">What the model sees</h3>
        <p className="mt-0.5 text-[13px] text-ink2">
          Anomaly score per reading; shaded where the dataset labels an attack.
        </p>
        <div className="mt-3" style={{ height: 220 }}>
          <ResponsiveContainer
            width="100%"
            height="100%"
            initialDimension={{ width: 500, height: 220 }}
          >
            <LineChart data={rows} {...common}>
              <CartesianGrid stroke={tokens.line} vertical={false} />
              {runs.map(([a, b]) => (
                <ReferenceArea
                  key={`${a}-${b}`}
                  x1={a}
                  x2={b}
                  fill={tokens.risk}
                  fillOpacity={0.14}
                  stroke="none"
                />
              ))}
              {xAxis}
              <YAxis
                stroke={tokens.ink3}
                tickLine={false}
                axisLine={false}
                width={40}
                fontSize={12}
                tickFormatter={fmtScore}
                domain={['auto', 'auto']}
              />
              <Tooltip content={<Tip />} cursor={{ stroke: tokens.line2 }} />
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
      </section>
      <section className="rounded-r3 border border-line bg-surface p-5">
        <h3 className="text-[15px] font-semibold">What the risk engine does with it</h3>
        <p className="mt-0.5 text-[13px] text-ink2">
          The asset&apos;s chance of compromise, against its normal level without the evidence.
        </p>
        <div className="mt-3" style={{ height: 220 }}>
          <ResponsiveContainer
            width="100%"
            height="100%"
            initialDimension={{ width: 500, height: 220 }}
          >
            <LineChart data={rows} {...common}>
              <CartesianGrid stroke={tokens.line} vertical={false} />
              {runs.map(([a, b]) => (
                <ReferenceArea
                  key={`${a}-${b}`}
                  x1={a}
                  x2={b}
                  fill={tokens.risk}
                  fillOpacity={0.14}
                  stroke="none"
                />
              ))}
              {xAxis}
              <YAxis
                stroke={tokens.ink3}
                tickLine={false}
                axisLine={false}
                width={48}
                fontSize={12}
                tickFormatter={fmtProbFine}
                domain={[0, 'auto']}
              />
              <Tooltip content={<Tip />} cursor={{ stroke: tokens.line2 }} />
              {normal ? (
                <ReferenceLine
                  y={normal.value}
                  stroke={tokens.ink3}
                  strokeDasharray="4 4"
                  label={{
                    value: 'Normal level',
                    fill: tokens.ink3,
                    fontSize: 12,
                    position: 'insideTopLeft',
                  }}
                />
              ) : null}
              <Line
                dataKey="p"
                stroke={tokens.risk}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
                type="stepAfter"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  )
}

/**
 * Live detection: recorded attack data from real industrial testbeds streams through the anomaly
 * model; each reading updates the target asset's chance of compromise and the city's threat level
 * (GET /api/replay/stream). The map shows which asset of the city the data belongs to.
 */
export function LivePage() {
  const sources = useReplaySources()
  const assets = useAssets()
  const timeline = useTimeline()
  const city = useCityData()
  const { log } = useActivity()
  const [source, setSource] = useState<'hai' | 'msu'>('hai')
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
      })),
    [points],
  )
  const last = points[points.length - 1]
  const peak = points.reduce<TimelinePoint | null>(
    (m, p) => (!m || p.p_after.value > m.p_after.value ? p : m),
    null,
  )
  const running = stream.running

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

  async function start() {
    setError(null)
    try {
      const r = await api.replayStart({ source, speed })
      setReplayId(r.replay_id)
    } catch (e) {
      setError(describeError(e, 'The replay could not start'))
    }
  }
  async function stop() {
    if (replayId) await api.replayStop(replayId).catch(() => undefined)
    setReplayId(null)
  }

  const states = useMemo(() => {
    const m = new Map<string, AssetState>()
    if (target && last && last.lr.value > 1) m.set(target, 'evidence')
    return m
  }, [target, last])

  return (
    <>
      <PageHeader eyebrow="Live detection" title="Watch the city react to a real attack">
        Recorded sensor data from real industrial testbeds streams through our anomaly model. When
        the model sees something wrong, the affected asset&apos;s chance of compromise rises and the
        risk engine re-scores the city, reading by reading.
      </PageHeader>

      <div className="grid grid-cols-[400px_minmax(0,1fr)] gap-6">
        <section className="rounded-r3 border border-line bg-surface p-5">
          <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-ink3">
            Choose the data
          </p>
          <div className="mt-3 space-y-2.5" role="radiogroup" aria-label="Replay data">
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
                  className={`w-full rounded-r2 border p-3.5 text-left transition-colors ${on ? 'border-accent bg-accent/10' : 'border-line2 hover:bg-hover'} disabled:opacity-70`}
                >
                  <p className="text-[14.5px] font-semibold">{d.title}</p>
                  <p className="mt-0.5 text-[13px] leading-snug text-ink2">{d.body}</p>
                  <p className="mt-1.5 text-[12.5px] text-ink3">
                    Feeds{' '}
                    <span className="font-medium text-ink2">{nameOf(targets[d.id] ?? null)}</span> ·{' '}
                    {d.license}
                  </p>
                </button>
              )
            })}
          </div>
          <div className="mt-4 flex items-center gap-2">
            <label className="sr-only" htmlFor="replay-speed">
              Replay speed
            </label>
            <select
              id="replay-speed"
              value={speed}
              disabled={running}
              onChange={(e) => setSpeed(Number(e.target.value))}
              className="h-10 rounded-r2 border border-line2 bg-surface2 px-3 text-[13.5px]"
            >
              {[50, 100, 300].map((s) => (
                <option key={s} value={s}>{`${s}× real time`}</option>
              ))}
            </select>
            {running ? (
              <button
                type="button"
                onClick={stop}
                className="h-10 flex-1 rounded-r2 border border-line2 text-[14px] font-semibold hover:bg-hover"
              >
                Stop
              </button>
            ) : (
              <button
                type="button"
                onClick={start}
                className="inline-flex h-10 flex-1 items-center justify-center gap-2 rounded-r2 bg-accent-bg text-[14px] font-semibold text-white hover:brightness-110"
              >
                <Icon name="play" />
                {points.length ? 'Replay again' : 'Start the replay'}
              </button>
            )}
          </div>
          {error ? (
            <p role="alert" className="mt-3 text-[13px] text-crit">
              {error}
            </p>
          ) : null}
          <ol className="mt-5 space-y-2.5 border-t border-line pt-4 text-[13px] text-ink2">
            <li className="flex gap-2.5">
              <span className="font-semibold text-ink">1</span> Each reading is scored by an anomaly
              model trained on normal operation.
            </li>
            <li className="flex gap-2.5">
              <span className="font-semibold text-ink">2</span> The score becomes evidence that
              raises or lowers the odds the asset is compromised.
            </li>
            <li className="flex gap-2.5">
              <span className="font-semibold text-ink">3</span> The risk engine re-runs the city
              with the new odds and sets the threat level.
            </li>
          </ol>
        </section>

        <section className="relative h-[460px] overflow-hidden rounded-r3 border border-line">
          <CityMap
            assets={city.assets}
            supply={city.supply}
            network={city.network}
            layer="risk"
            states={states}
            involved={target ? new Set([target]) : null}
            labels={target ? [target] : []}
            onSelect={() => undefined}
          >
            <div className="pointer-events-none absolute left-4 top-4 rounded-r2 border border-line2 bg-surface/90 px-4 py-3 shadow-lg backdrop-blur">
              <p className="text-[12px] text-ink3">
                {running ? 'Streaming now' : points.length ? 'Replay finished' : 'Ready'}
              </p>
              <p className="text-[15px] font-semibold">{nameOf(target)}</p>
              {last ? (
                <p className="mt-1 text-[13px] text-ink2">
                  Chance of compromise <Num n={last.p_after} format={fmtProbFine} />
                </p>
              ) : null}
            </div>
          </CityMap>
        </section>
      </div>

      <div className="my-6 grid grid-cols-4 gap-4" data-testid="live-tiles">
        {[
          {
            label: 'Anomaly score',
            n: last?.score,
            f: fmtScore,
            note: 'from the model, this reading',
          },
          { label: 'Evidence', n: last?.lr, f: fmtLr, note: 'how much the odds move' },
          {
            label: 'Chance of compromise',
            n: last?.p_after,
            f: fmtProbFine,
            note: 'with the evidence',
          },
          {
            label: 'Normal level',
            n: last?.p_before,
            f: fmtProbFine,
            note: 'without any evidence',
          },
        ].map((t) => (
          <div key={t.label} className="rounded-r3 border border-line bg-surface p-4">
            <p className="text-[13px] text-ink3">{t.label}</p>
            <p className="mt-1 text-[24px] font-semibold leading-tight">
              {t.n ? <Num n={t.n} format={t.f} /> : '—'}
            </p>
            <p className="text-[12.5px] text-ink3">{t.note}</p>
          </div>
        ))}
      </div>

      {rows.length ? (
        <Charts rows={rows} normal={last?.p_before ?? null} />
      ) : (
        <p className="rounded-r3 border border-dashed border-line2 p-8 text-center text-ink2">
          Start the replay to see the model&apos;s readings and the asset&apos;s chance of
          compromise move.
        </p>
      )}

      <p className="mt-6 text-[13.5px] text-ink2">
        City threat level now:{' '}
        <span className="font-semibold text-ink">
          {LEVEL[last?.threat_level ?? timeline.data?.threat_level ?? 'baseline']}
        </span>
        <ProvenanceMark
          badge={{
            kind: 'ASSUMPTION',
            detail: 'threat_level_ratios: elevated at 1.1 x baseline, high at 1.3 x',
          }}
        />
        {peak ? (
          <>
            {' '}
            · Peak chance of compromise this run: <Num n={peak.p_after} format={fmtProbFine} />
          </>
        ) : null}
      </p>
    </>
  )
}
