import { useEffect, useRef, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from 'recharts'
import { api } from '../api/client'
import { useAssets, useTimeline } from '../api/hooks'
import { useReplayStream } from '../api/sse'
import type { ReplaySource, ThreatLevel, TimelinePoint } from '../api/types'
import { threatRows, type ThreatRow } from '../chartData'
import { Num } from '../components/Num'
import { ProvenanceMark } from '../components/ProvenanceMark'
import { Term } from '../components/Term'
import { fmtPhe, fmtProbFine } from '../format'
import { useTokens } from '../graph/tokens'
import { useActivity } from '../state/activity'

const LEVEL_LABEL = { baseline: 'Baseline', elevated: 'Elevated', high: 'High' } as const

/** A clock time for a real timestamp; the synthetic source labels ticks "synthetic t+Ns". */
function tickLabel(ts: string): string {
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? ts : d.toLocaleTimeString('en-GB')
}

function Tip({ active, payload }: TooltipProps<number, string>) {
  const row = active ? (payload?.[0]?.payload as ThreatRow | undefined) : undefined
  if (!row) return null
  return (
    <div className="rounded-r2 border border-line2 bg-surface2 px-3 py-2 text-[13px] shadow-lg">
      <div className="text-ink3">{tickLabel(row.ts)}</div>
      <div>
        <Num n={row.riskNum} format={fmtPhe} unit="PHE" />
      </div>
      <div className="text-ink2">{LEVEL_LABEL[row.level]}</div>
    </div>
  )
}

/**
 * Threat over time (P6-4 ThreatTimeline): city risk over the replay ticks with the controls to
 * start a replay of recorded attack data. Points arrive from GET /api/timeline and, while a replay
 * runs, from the SSE stream; the line is the API's city risk at each tick.
 */
export function ThreatTimeline() {
  const tokens = useTokens()
  const timeline = useTimeline()
  const assets = useAssets()
  const { log } = useActivity()
  const [source, setSource] = useState<ReplaySource>('hai')
  const [speed, setSpeed] = useState(50)
  const [replayId, setReplayId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const stream = useReplayStream(replayId)
  const finished = useRef(false)
  const names = new Map((assets.data ?? []).map((a) => [a.asset_id, a.name]))

  useEffect(() => {
    if (replayId && !stream.running && stream.points.length > 0 && !finished.current) {
      finished.current = true
      const peak = stream.points[stream.points.length - 1]
      log({
        kind: 'replay',
        title: `Replay finished on ${source === 'hai' ? 'water plant' : source === 'msu' ? 'grid relay' : 'synthetic'} data`,
        detail: 'Risk at the last tick',
        effect: peak.city_risk,
        effectFormat: 'phe',
        source: peak.score.badge.kind, // the data's own provenance (stub and synthetic: SYNTHETIC)
        assetId: peak.asset_id,
        status: 'Done',
      })
    }
  }, [replayId, stream.running, stream.points, source, log])

  async function start() {
    setError(null)
    try {
      finished.current = false
      // No file: the API plays the first replay file it has for the source (P5-1, D-521).
      const r = await api.replayStart({ source, speed })
      setReplayId(r.replay_id)
      log({
        kind: 'replay',
        title: `Replay started on ${source === 'hai' ? 'water plant' : source === 'msu' ? 'grid relay' : 'synthetic'} data`,
        source: source === 'synthetic' ? 'SYNTHETIC' : 'MODEL',
        status: 'Running',
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The replay could not start')
    }
  }

  async function stop() {
    if (replayId) await api.replayStop(replayId).catch(() => undefined)
    setReplayId(null)
  }

  if (timeline.isLoading) return <p className="text-ink3">Loading the timeline…</p>
  if (!timeline.data) return <p className="text-ink3">The timeline is not available yet.</p>

  const rows = threatRows(timeline.data, stream.points)
  const first = rows[0] as ThreatRow | undefined
  const last = rows[rows.length - 1] as ThreatRow | undefined
  const levelChanges = rows.filter((r) => r.changed)
  // Before any replay the timeline is empty: show the live state the API reports (D-527).
  const latestRisk = last?.riskNum ?? timeline.data.city_risk
  const latestLevel: ThreatLevel = last?.level ?? timeline.data.threat_level ?? 'baseline'
  const baselineRisk = timeline.data.baseline?.value ?? first?.risk
  // The replayed asset's own probability is what moves visibly (city risk barely does, D-519).
  const livePoints = stream.points.length ? stream.points : timeline.data.points
  const latestPoint = livePoints[livePoints.length - 1] as TimelinePoint | undefined
  // Keep at least a +/-2 % band around baseline so a one-trial flicker is not drawn as a drop.
  const pad = (baselineRisk ?? 0) * 0.02

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <p className="max-w-[64ch] text-[15px] text-ink2">
          A replay of recorded attack data against the city. Latest city risk{' '}
          {latestRisk ? <Num n={latestRisk} format={fmtPhe} unit="PHE" /> : '—'}, threat level{' '}
          <strong className="font-medium text-ink">{LEVEL_LABEL[latestLevel]}</strong>
          <ProvenanceMark
            badge={{ kind: 'ASSUMPTION', detail: 'threat_level_ratios: elevated 1.1, high 1.3' }}
          />
          .
        </p>
        <div className="flex items-center gap-2">
          <select
            aria-label="Replay data"
            className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-[13.5px]"
            value={source}
            onChange={(e) => setSource(e.target.value as ReplaySource)}
          >
            <option value="hai">Water plant (HAI)</option>
            <option value="msu">Grid relay (MSU)</option>
            <option value="synthetic">Synthetic</option>
          </select>
          <select
            aria-label="Replay speed"
            className="h-9 rounded-r2 border border-line2 bg-surface px-3 text-[13.5px]"
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))}
          >
            {[10, 50, 100].map((s) => (
              <option key={s} value={s}>{`${s}× speed`}</option>
            ))}
          </select>
          {stream.running ? (
            <button
              type="button"
              onClick={stop}
              className="h-9 rounded-r2 border border-line2 bg-surface px-4 text-[13.5px] font-medium hover:bg-hover"
            >
              Stop
            </button>
          ) : (
            <button
              type="button"
              onClick={start}
              className="h-9 rounded-r2 bg-accent-bg px-4 text-[13.5px] font-medium text-white hover:brightness-110"
            >
              Replay
            </button>
          )}
        </div>
      </div>
      {latestPoint ? (
        <p className="mt-3 max-w-[72ch] text-[15px] text-ink2" data-testid="replay-asset">
          <strong className="font-medium text-ink">
            {names.get(latestPoint.asset_id) ?? latestPoint.asset_id}
          </strong>
          : chance of compromise <Num n={latestPoint.p_before} format={fmtProbFine} /> without the
          replay, <Num n={latestPoint.p_after} format={fmtProbFine} /> with it.{' '}
          <Term k="evidence" /> multiplies the odds by{' '}
          <Num n={latestPoint.lr} format={(v) => `${v.toFixed(2)}`} />
          {latestPoint.attack ? ', and the replay labels this tick as an attack' : ''}.
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="mt-3 text-[13.5px] text-risk">
          {error}. Check that the API is running, then try again.
        </p>
      ) : null}
      <div className="mt-4" style={{ height: 320 }} data-testid="threat-chart">
        <ResponsiveContainer
          width="100%"
          height="100%"
          initialDimension={{ width: 800, height: 320 }}
        >
          <LineChart data={rows} margin={{ top: 12, right: 24, bottom: 8, left: 8 }}>
            <CartesianGrid stroke={tokens.line} vertical={false} />
            <XAxis dataKey="index" hide />
            <YAxis
              tickFormatter={(v: number) => fmtPhe(v)}
              stroke={tokens.ink3}
              tickLine={false}
              axisLine={false}
              width={56}
              domain={
                baselineRisk === undefined
                  ? ['auto', 'auto']
                  : [
                      (min: number) => Math.min(min, baselineRisk - pad),
                      (max: number) => Math.max(max, baselineRisk + pad),
                    ]
              }
            />
            <Tooltip content={<Tip />} cursor={{ stroke: tokens.line2 }} />
            <ReferenceLine
              y={baselineRisk}
              stroke={tokens.ink3}
              strokeDasharray="4 4"
              label={{
                value: 'Baseline',
                fill: tokens.ink3,
                fontSize: 12,
                position: 'insideBottomRight',
              }}
            />
            <Line
              dataKey="risk"
              type="monotone"
              stroke={tokens.risk}
              strokeWidth={2.4}
              dot={false}
              isAnimationActive={false}
            />
            {levelChanges.map((r) => (
              <ReferenceDot
                key={r.index}
                x={r.index}
                y={r.risk}
                r={5}
                fill={tokens.risk}
                stroke={tokens.surface}
                strokeWidth={2}
                label={{
                  value: LEVEL_LABEL[r.level],
                  fill: tokens.ink2,
                  fontSize: 12,
                  position: 'top',
                }}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 max-w-[78ch] text-[13px] text-ink3">
        The line is the whole city's risk. It barely moves during a replay: in this city the device
        being replayed already counts as lost in the baseline simulation, so more evidence about it
        cannot raise city-wide risk. What changes is that device's own chance of compromise, shown
        above the chart.
      </p>
      {timeline.data.kev_markers.length ? (
        <p className="mt-3 text-[13px] text-ink3">
          Flaws on these assets that CISA lists as exploited in the wild, with the date each was
          listed:{' '}
          {timeline.data.kev_markers.map((k, i) => (
            <span key={`${k.cve_id}-${k.asset_id}`}>
              {i ? ', ' : ''}
              {k.cve_id} ({k.date_added})
            </span>
          ))}
          <ProvenanceMark
            badge={{ kind: 'FEED', detail: 'CISA KEV catalogue, from the cached feed' }}
          />
        </p>
      ) : null}
    </div>
  )
}
