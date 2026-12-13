import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { ReplanKpis, Resource } from '../types'

interface Props {
  kpis: ReplanKpis
  resources: Resource[]
}

export function UtilizationChart({ kpis, resources }: Props) {
  const data = resources.map((resource) => ({
    name: resource.name,
    Antes: Math.round((kpis.utilization_before[resource.id] ?? 0) * 1000) / 10,
    Después: Math.round((kpis.utilization_after[resource.id] ?? 0) * 1000) / 10,
  }))

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 shadow-xl">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
        Utilización de recursos (%)
      </h2>
      <p className="mb-4 text-xs text-slate-500">Antes vs después de la perturbación.</p>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 8 }}>
          <CartesianGrid horizontal={false} stroke="#1e293b" />
          <XAxis
            type="number"
            domain={[0, 100]}
            tick={{ fontSize: 11, fill: '#94a3b8' }}
            stroke="#334155"
            unit="%"
          />
          <YAxis
            type="category"
            dataKey="name"
            width={140}
            tick={{ fontSize: 11, fill: '#cbd5e1' }}
            stroke="#334155"
          />
          <Tooltip
            cursor={{ fill: 'rgba(148,163,184,0.06)' }}
            contentStyle={{
              background: '#0f172a',
              border: '1px solid #334155',
              borderRadius: 8,
              fontSize: 12,
            }}
            formatter={(value) => [`${value}%`]}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="Antes" fill="#6366f1" barSize={12} radius={[0, 4, 4, 0]} />
          <Bar dataKey="Después" fill="#f59e0b" barSize={12} radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </section>
  )
}
