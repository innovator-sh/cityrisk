import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from 'recharts'
import { usePlan } from '../api/hooks'
import { planRows, type PlanRow } from '../chartData'
import { Num } from '../components/Num'
import { fmtHours, fmtPhe } from '../format'
import { useTokens } from '../graph/tokens'

function Tip({ active, payload }: TooltipProps<number, string>) {
  const row = active ? (payload?.[0]?.payload as PlanRow | undefined) : undefined
  if (!row) return null
  return (
    <div className="rounded-r2 border border-line2 bg-surface2 px-3 py-2 text-[13px] shadow-lg">
      <div className="mb-1 text-ink3">After {fmtHours(row.hours)} of work</div>
      <div className="text-accent">
        CityRisk plan <Num n={row.oursNum} format={fmtPhe} unit="PHE" />
      </div>
      <div className="text-ink2">
        CVSS-first <Num n={row.baselineNum} format={fmtPhe} unit="PHE" />
      </div>
    </div>
  )
}

/**
 * City risk against hours of fixing work for two orders of work (P6-4 PlanChart): the CityRisk
 * plan (greedy by risk removed per hour) and the CVSS-first baseline. Both curves come from
 * POST /api/plan; the lines are labelled directly, not in a legend.
 */
export function PlanChart() {
  const tokens = useTokens()
  const plan = usePlan(40)
  if (plan.isLoading) return <p className="text-ink3">Loading the plan…</p>
  if (!plan.data) return <p className="text-ink3">The plan is not available yet.</p>
  const rows = planRows(plan.data)
  const oursEnd = plan.data.ours_curve[plan.data.ours_curve.length - 1]?.city_risk
  const baseEnd = plan.data.baseline_curve[plan.data.baseline_curve.length - 1]?.city_risk
  return (
    <div>
      <p className="max-w-[64ch] text-[15px] text-ink2">
        City risk starts at <Num n={plan.data.before} format={fmtPhe} unit="PHE" />. With{' '}
        <Num n={plan.data.budget_hours} format={fmtHours} /> of work the CityRisk plan takes it down
        to {oursEnd ? <Num n={oursEnd} format={fmtPhe} unit="PHE" /> : 'nothing'}. Patching in CVSS
        order gets to {baseEnd ? <Num n={baseEnd} format={fmtPhe} unit="PHE" /> : 'nothing'}.
      </p>
      <div className="mt-4" style={{ height: 320 }}>
        <ResponsiveContainer
          width="100%"
          height="100%"
          initialDimension={{ width: 800, height: 320 }}
        >
          <LineChart data={rows} margin={{ top: 12, right: 112, bottom: 30, left: 8 }}>
            <CartesianGrid stroke={tokens.line} vertical={false} />
            <XAxis
              dataKey="hours"
              type="number"
              domain={[0, plan.data.budget_hours.value]}
              tickFormatter={(v: number) => `${v} h`}
              stroke={tokens.ink3}
              tickLine={false}
              label={{
                value: 'Hours of fixing work',
                position: 'insideBottom',
                offset: -18,
                fill: tokens.ink3,
                fontSize: 12.5,
              }}
            />
            <YAxis
              tickFormatter={(v: number) => fmtPhe(v)}
              stroke={tokens.ink3}
              tickLine={false}
              axisLine={false}
              width={70}
              label={{
                value: 'City risk left (PHE)',
                angle: -90,
                position: 'insideLeft',
                offset: 4,
                fill: tokens.ink3,
                fontSize: 12.5,
              }}
            />
            <Tooltip content={<Tip />} cursor={{ stroke: tokens.line2 }} />
            <Line
              dataKey="baseline"
              type="stepAfter"
              stroke={tokens.ink3}
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={false}
              isAnimationActive={false}
              label={({ x, y, index }: { x: number; y: number; index: number }) =>
                index === rows.length - 1 ? (
                  <text x={x + 10} y={y + 4} fill={tokens.ink3} fontSize={13} fontWeight={500}>
                    CVSS-first
                  </text>
                ) : (
                  <g />
                )
              }
            />
            <Line
              dataKey="ours"
              type="stepAfter"
              stroke={tokens.accent}
              strokeWidth={2.6}
              dot={false}
              isAnimationActive={false}
              label={({ x, y, index }: { x: number; y: number; index: number }) =>
                index === rows.length - 1 ? (
                  <text x={x + 10} y={y + 4} fill={tokens.accent} fontSize={13} fontWeight={500}>
                    CityRisk plan
                  </text>
                ) : (
                  <g />
                )
              }
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 text-[13px] text-ink3">
        Devices that cannot be patched in place are skipped in both plans.
      </p>
    </div>
  )
}
