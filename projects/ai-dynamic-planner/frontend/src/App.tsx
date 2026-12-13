import { useState } from 'react'
import { API_URL, fetchDefaultScenario, postPlan, postReplan } from './api'
import { ControlPanel } from './components/ControlPanel'
import { GanttChart } from './components/GanttChart'
import { KpiCards } from './components/KpiCards'
import { UtilizationChart } from './components/UtilizationChart'
import type {
  DisruptionForm,
  PlanResponse,
  ReplanResponse,
  Scenario,
  Stage,
  Resource,
} from './types'

const initialDisruption: DisruptionForm = {
  stageId: '',
  startPeriod: 30,
  delayFactor: 1.5,
  newCapacity: '',
}

export default function App() {
  const [scenario, setScenario] = useState<Scenario | null>(null)
  const [demand, setDemand] = useState(500)
  const [capacities, setCapacities] = useState<Record<string, number>>({})
  const [disruption, setDisruption] = useState<DisruptionForm>(initialDisruption)
  const [planResponse, setPlanResponse] = useState<PlanResponse | null>(null)
  const [replanResponse, setReplanResponse] = useState<ReplanResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleLoadScenario = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchDefaultScenario()
      setScenario(data)
      setDemand(data.target_demand)
      setCapacities(
        Object.fromEntries(data.resources.map((r) => [r.id, r.capacity_per_period])),
      )
      setDisruption((current) => ({
        ...current,
        stageId: data.stages.at(-1)?.id ?? data.stages[0]?.id ?? '',
      }))
      setPlanResponse(null)
      setReplanResponse(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  const handleSimulate = async () => {
    if (!scenario) return
    if (!Number.isFinite(demand) || demand <= 0) {
      setError('La demanda debe ser un número mayor que 0.')
      return
    }
    const rawCapacity = disruption.newCapacity.trim()
    const overrideCapacity = rawCapacity === '' ? null : Number(rawCapacity)
    if (overrideCapacity !== null && (!Number.isFinite(overrideCapacity) || overrideCapacity < 1)) {
      setError('La nueva capacidad debe ser ≥ 1 o dejarse vacía.')
      return
    }
    if (!disruption.stageId) {
      setError('Selecciona la etapa afectada por la perturbación.')
      return
    }

    setLoading(true)
    setError(null)
    try {
      const resources: Resource[] = scenario.resources.map((resource) => ({
        ...resource,
        capacity_per_period:
          capacities[resource.id] ?? resource.capacity_per_period,
      }))
      const stages: Stage[] = scenario.stages

      const plan = await postPlan({
        stages,
        resources,
        target_demand: demand,
        n_simulations: 40,
        seed: 42,
      })
      const replan = await postReplan({
        stages,
        resources,
        target_demand: demand,
        base_plan: plan.plan,
        disruption: {
          start_period: Math.max(0, Math.round(disruption.startPeriod)),
          stage_id: disruption.stageId,
          delay_factor: disruption.delayFactor > 0 ? disruption.delayFactor : 1,
          new_resource_capacity: overrideCapacity,
        },
        penalty_weight: 1,
      })
      setPlanResponse(plan)
      setReplanResponse(replan)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-800 bg-slate-900/50">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div>
            <h1 className="text-xl font-bold text-white">AI Dynamic Planner</h1>
            <p className="text-xs text-slate-400">
              Planificación RCPSP + IA predictiva y replanificación ante disrupciones
            </p>
          </div>
          <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-[11px] text-slate-400">
            API · {API_URL}
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
        <KpiCards
          planResponse={planResponse}
          replan={replanResponse}
          resources={scenario?.resources ?? []}
        />

        <div className="grid gap-6 lg:grid-cols-[330px_1fr]">
          <ControlPanel
            scenario={scenario}
            demand={demand}
            capacities={capacities}
            disruption={disruption}
            loading={loading}
            error={error}
            onLoadScenario={handleLoadScenario}
            onDemandChange={setDemand}
            onCapacityChange={(id, value) =>
              setCapacities((current) => ({ ...current, [id]: value }))
            }
            onDisruptionChange={(patch) =>
              setDisruption((current) => ({ ...current, ...patch }))
            }
            onSimulate={handleSimulate}
          />

          <div className="space-y-6">
            {replanResponse && scenario ? (
              <>
                <GanttChart
                  before={replanResponse.before}
                  after={replanResponse.after}
                  scenario={scenario}
                />
                <UtilizationChart
                  kpis={replanResponse.kpis}
                  resources={scenario.resources}
                />
              </>
            ) : (
              <section className="flex min-h-[360px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-700 bg-slate-900/30 p-10 text-center">
                <p className="text-sm font-semibold text-slate-200">
                  Sin cronograma todavía
                </p>
                <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-500">
                  Carga el escenario demo, ajusta demanda y recursos, define una perturbación y
                  pulsa «Simular y replanificar» para comparar el plan inicial con el reajustado
                  por IA.
                </p>
              </section>
            )}
          </div>
        </div>

        <footer className="pb-6 text-center text-[11px] text-slate-600">
          Motor RCPSP (SSGS) · RandomForest para duración/merma · Monte Carlo para riesgo
        </footer>
      </main>
    </div>
  )
}
