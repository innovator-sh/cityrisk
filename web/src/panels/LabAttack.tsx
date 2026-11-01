import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from 'recharts'
import { useLab } from '../api/hooks'
import type { LabPoint } from '../api/types'
import { Num } from '../components/Num'
import { fmtPhe, fmtProb } from '../format'
import { useTokens } from '../graph/tokens'

interface LabRow {
  index: number
  p: number
  event: string | null
  point: LabPoint
}

const EVENT_LABEL: Record<string, string> = {
  connect: 'Connect',
  login_failed: 'Failed login',
  rejected: 'Refused',
  default_cred_ok: 'Default password works',
  register_read: 'Read register',
  register_write: 'Write register',
}
const label = (e: string) => EVENT_LABEL[e] ?? e
const LABELLED = new Set(['default_cred_ok', 'register_write'])

function Tip({ active, payload }: TooltipProps<number, string>) {
  const row = active ? (payload?.[0]?.payload as LabRow | undefined) : undefined
  if (!row) return null
  const pt = row.point
  return (
    <div className="rounded-r2 border border-line2 bg-surface2 px-3 py-2 text-[13px] shadow-lg">
      <div className="text-ink2">
        Lab clock <Num n={pt.t_s} format={(v) => `${v} s`} />
      </div>
      <div>
        Chance this asset is compromised <Num n={pt.p} format={fmtProb} />
      </div>
      <div className="text-ink2">
        Exploit chance of the device's own flaw, before the route is counted{' '}
        <Num n={pt.p_entry} format={fmtProb} />
      </div>
      <div className="text-ink2">
        City risk <Num n={pt.city_risk} format={fmtPhe} unit="PHE" />
      </div>
      <div className="text-ink2">
        Evidence strength <Num n={pt.lr} format={(v) => `×${v.toFixed(1)}`} />
      </div>
      {row.event ? <div className="text-ink2">{label(row.event)}</div> : null}
    </div>
  )
}

/**
 * Recorded lab attack (P9-B, defects.md D-902): a scripted attacker against a toy PLC, recorded
 * at dev time and replayed through the likelihood-ratio update for one asset. It is never live.
 * The event strengths are assumptions, and the badges say so. The line is the API's chance that
 * this asset is compromised at each tick, the route to it included (the same P the asset sheet
 * shows); nothing is derived here.
 */
export function LabAttack() {
  const tokens = useTokens()
  const lab = useLab()
  if (lab.isLoading) return <p className="text-ink2">Loading the lab recording…</p>
  if (!lab.data || !lab.data.points.length) {
    return <p className="text-ink2">The lab recording is not available yet.</p>
  }
  const rows: LabRow[] = lab.data.points.map((point, index) => ({
    index,
    p: point.p.value,
    event: point.event,
    point,
  }))
  const peak = rows.reduce((a, b) => (b.p > a.p ? b : a))
  const marks = rows.filter((r) => r.event && r.event !== 'connect')
  // Label an event only on the first of consecutive ticks with the same event; every tick keeps
  // its marker, so a run of writes reads "Write register" once instead of overprinting itself.
  const labelled = new Set(
    marks
      .filter((r) => LABELLED.has(r.event ?? '') && rows[r.index - 1]?.event !== r.event)
      .map((r) => r.index),
  )

  return (
    <div>
      <p className="max-w-[64ch] text-[15px] text-ink2">
        Recorded lab attack (replayed, not live). A scripted attacker guesses passwords on a toy
        controller standing in for {lab.data.asset_id}, then uses the vendor default. Each event
        raises the chance that this asset is compromised, counting the attacker's route to it. At
        the peak that chance is <Num n={peak.point.p} format={fmtProb} /> and city risk is{' '}
        <Num n={peak.point.city_risk} format={fmtPhe} unit="PHE" />.
      </p>
      <div className="mt-4" style={{ height: 300 }} data-testid="lab-chart">
        <ResponsiveContainer
          width="100%"
          height="100%"
          initialDimension={{ width: 800, height: 300 }}
        >
          <LineChart data={rows} margin={{ top: 12, right: 24, bottom: 8, left: 8 }}>
            <CartesianGrid stroke={tokens.line} vertical={false} />
            <XAxis dataKey="index" hide />
            <YAxis
              tickFormatter={(v: number) => fmtProb(v)}
              stroke={tokens.ink3}
              tickLine={false}
              axisLine={false}
              width={48}
              domain={[0, 'auto']}
            />
            <Tooltip content={<Tip />} cursor={{ stroke: tokens.line2 }} />
            <Line
              dataKey="p"
              type="stepAfter"
              stroke={tokens.risk}
              strokeWidth={2.4}
              dot={false}
              isAnimationActive={false}
            />
            {marks.map((r) => (
              <ReferenceDot
                key={r.index}
                x={r.index}
                y={r.p}
                r={4}
                fill={tokens.risk}
                stroke={tokens.surface}
                strokeWidth={2}
                label={
                  r.event && labelled.has(r.index)
                    ? { value: label(r.event), fill: tokens.ink2, fontSize: 12, position: 'top' }
                    : undefined
                }
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-[13px] text-ink2">
        Recording {lab.data.sha256.slice(0, 12)}…, {lab.data.source}.
      </p>
    </div>
  )
}
