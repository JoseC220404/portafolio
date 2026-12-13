import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { Plan, Scenario } from '../types'

interface Row {
  label: string
  stageName: string
  resourceName: string
  offset: number
  duration: number
  start: number
  end: number
  plan: 'before' | 'after'
  frozen: boolean
}

interface Props {
  before: Plan
  after: Plan
  scenario: Scenario
}

function TooltipBox({ active, payload }: { active?: boolean; payload?: Array<{ payload: Row }> }) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-900/95 px-3 py-2 text-xs shadow-xl">
      <p className="font-semibold text-slate-100">{row.stageName}</p>
      <p className="text-slate-400">{row.resourceName}</p>
      <p className="mt-1 text-slate-200">
        {row.plan === 'before' ? 'Plan inicial' : 'Plan reajustado'}: {row.start} → {row.end} (
        {row.duration} p){row.frozen ? ' · congelada' : ''}
      </p>
    </div>
  )
}

export function GanttChart({ before, after, scenario }: Props) {
  const stageNames = new Map(scenario.stages.map((s) => [s.id, s.name]))
  const resourceNames = new Map(scenario.resources.map((r) => [r.id, r.name]))

  const toRow = (plan: Plan, tag: 'before' | 'after'): Row[] =>
    plan.schedule.map((entry) => ({
      label: `${stageNames.get(entry.stage_id) ?? entry.stage_id} · ${
        tag === 'before' ? 'Inicial' : 'Reajustado'
      }`,
      stageName: stageNames.get(entry.stage_id) ?? entry.stage_id,
      resourceName: resourceNames.get(entry.resource_id) ?? entry.resource_id,
      offset: entry.start,
      duration: Math.max(entry.duration, 0),
      start: entry.start,
      end: entry.end,
      plan: tag,
      frozen: entry.frozen,
    }))

  const rows = [...toRow(before, 'before'), ...toRow(after, 'after')]
  const maxEnd = Math.max(
    1,
    ...before.schedule.map((e) => e.end),
    ...after.schedule.map((e) => e.end),
  )
  const height = rows.length * 36 + 24

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 shadow-xl">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
            Cronograma: inicial vs reajustado
          </h2>
          <p className="text-xs text-slate-500">Barras por etapa y recurso, en periodos.</p>
        </div>
        <div className="flex items-center gap-4 text-xs text-slate-300">
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> Plan inicial
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> Reajustado
          </span>
        </div>
      </div>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
          <CartesianGrid horizontal={false} stroke="#1e293b" />
          <XAxis
            type="number"
            domain={[0, maxEnd]}
            tick={{ fontSize: 11, fill: '#94a3b8' }}
            stroke="#334155"
            unit="p"
          />
          <YAxis
            type="category"
            dataKey="label"
            width={190}
            tick={{ fontSize: 11, fill: '#cbd5e1' }}
            stroke="#334155"
          />
          <Tooltip content={(props: any) => <TooltipBox {...props} />} cursor={{ fill: 'rgba(148,163,184,0.06)' }} />
          <Bar dataKey="offset" stackId="gantt" fill="transparent" isAnimationActive={false} />
          <Bar dataKey="duration" stackId="gantt" barSize={16} isAnimationActive={false}>
            {rows.map((row, index) => (
              <Cell
                key={index}
                fill={row.plan === 'before' ? '#6366f1' : '#f59e0b'}
                fillOpacity={row.frozen ? 0.55 : 1}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </section>
  )
}
