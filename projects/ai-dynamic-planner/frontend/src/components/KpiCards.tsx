import type { PlanResponse, ReplanResponse, Resource } from '../types'

interface Props {
  planResponse: PlanResponse | null
  replan: ReplanResponse | null
  resources: Resource[]
}

const pct = (value: number) => `${(value * 100).toFixed(1)}%`

export function KpiCards({ planResponse, replan, resources }: Props) {
  const kpis = replan?.kpis
  const nameOf = (id: string | null | undefined) =>
    id ? (resources.find((r) => r.id === id)?.name ?? id) : '—'
  const maxUtil = (values?: Record<string, number>) =>
    values && Object.keys(values).length ? Math.max(...Object.values(values)) : 0
  const ai = planResponse?.sensitivity.ai_adjusted
  const onTime = planResponse
    ? pct(planResponse.sensitivity.on_time_probability)
    : '—'

  const cards = [
    {
      label: 'Makespan (antes → después)',
      value: kpis ? `${kpis.makespan_before} → ${kpis.makespan_after} p` : '—',
      hint: kpis
        ? `${kpis.makespan_delta >= 0 ? '+' : ''}${kpis.makespan_delta} p (${kpis.makespan_delta_pct.toFixed(2)}%)`
        : 'Ejecuta una simulación',
      tone: kpis && kpis.makespan_delta > 0 ? 'text-rose-400' : 'text-emerald-400',
    },
    {
      label: 'Utilización máxima',
      value: kpis
        ? `${pct(maxUtil(kpis.utilization_before))} → ${pct(maxUtil(kpis.utilization_after))}`
        : '—',
      hint: kpis?.bottleneck_after ? nameOf(kpis.bottleneck_after) : 'Sin recursos',
      tone: 'text-sky-400',
    },
    {
      label: 'Cuello de botella',
      value: kpis
        ? `${nameOf(kpis.bottleneck_before)} → ${nameOf(kpis.bottleneck_after)}`
        : '—',
      hint: 'Mayor utilización media',
      tone: 'text-amber-400',
    },
    {
      label: 'Riesgo IA (Monte Carlo)',
      value: onTime,
      hint: ai
        ? `p90 ${ai.simulated_p90} p · merma ${pct(planResponse?.sensitivity.expected_waste_rate ?? 0)}`
        : 'Probabilidad de cumplir el plazo',
      tone: 'text-fuchsia-400',
    },
  ]

  return (
    <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <article
          key={card.label}
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 shadow-lg"
        >
          <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
            {card.label}
          </p>
          <p className={`mt-1.5 text-lg font-bold leading-tight ${card.tone}`}>{card.value}</p>
          <p className="mt-1 text-xs text-slate-500">{card.hint}</p>
        </article>
      ))}
    </section>
  )
}
