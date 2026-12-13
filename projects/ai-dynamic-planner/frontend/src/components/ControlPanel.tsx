import type { DisruptionForm, Scenario } from '../types'

interface Props {
  scenario: Scenario | null
  demand: number
  capacities: Record<string, number>
  disruption: DisruptionForm
  loading: boolean
  error: string | null
  onLoadScenario: () => void
  onDemandChange: (value: number) => void
  onCapacityChange: (id: string, value: number) => void
  onDisruptionChange: (patch: Partial<DisruptionForm>) => void
  onSimulate: () => void
}

const inputClass =
  'w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 outline-none focus:border-indigo-500'

export function ControlPanel({
  scenario,
  demand,
  capacities,
  disruption,
  loading,
  error,
  onLoadScenario,
  onDemandChange,
  onCapacityChange,
  onDisruptionChange,
  onSimulate,
}: Props) {
  return (
    <aside className="flex h-fit flex-col gap-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 shadow-xl">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          Panel de control
        </h2>
        <button
          type="button"
          onClick={onLoadScenario}
          className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 transition hover:border-indigo-500 hover:text-white"
        >
          Escenario demo
        </button>
      </div>

      {scenario ? (
        <div className="space-y-1">
          <p className="text-sm font-semibold text-white">{scenario.name}</p>
          <p className="text-xs leading-relaxed text-slate-400">{scenario.description}</p>
        </div>
      ) : (
        <p className="rounded-lg border border-dashed border-slate-700 p-3 text-xs text-slate-400">
          Carga el escenario de demostración para empezar.
        </p>
      )}

      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-400" htmlFor="demand">
          Demanda objetivo (unidades)
        </label>
        <input
          id="demand"
          type="number"
          min={1}
          step={10}
          className={inputClass}
          value={demand}
          onChange={(e) => onDemandChange(Number(e.target.value))}
        />
      </div>

      <div>
        <p className="mb-2 text-xs font-medium text-slate-400">Capacidad por recurso</p>
        <div className="grid grid-cols-2 gap-2">
          {scenario?.resources.map((resource) => (
            <label key={resource.id} className="space-y-1">
              <span className="block truncate text-[11px] text-slate-400">{resource.name}</span>
              <input
                type="number"
                min={1}
                step={1}
                className={inputClass}
                value={capacities[resource.id] ?? resource.capacity_per_period}
                onChange={(e) => onCapacityChange(resource.id, Number(e.target.value))}
              />
            </label>
          ))}
        </div>
      </div>

      <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-amber-400">
          Perturbación
        </p>
        <label className="block space-y-1">
          <span className="text-[11px] text-slate-400">Etapa afectada</span>
          <select
            className={inputClass}
            value={disruption.stageId}
            onChange={(e) => onDisruptionChange({ stageId: e.target.value })}
          >
            {scenario?.stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stage.name}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Periodo de inicio</span>
            <input
              type="number"
              min={0}
              className={inputClass}
              value={disruption.startPeriod}
              onChange={(e) => onDisruptionChange({ startPeriod: Number(e.target.value) })}
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Factor retraso</span>
            <input
              type="number"
              min={0.1}
              step={0.1}
              className={inputClass}
              value={disruption.delayFactor}
              onChange={(e) => onDisruptionChange({ delayFactor: Number(e.target.value) })}
            />
          </label>
        </div>
        <label className="block space-y-1">
          <span className="text-[11px] text-slate-400">
            Nueva capacidad (opcional, vacío = sin cambio)
          </span>
          <input
            type="number"
            min={1}
            step={1}
            placeholder="Sin cambio"
            className={inputClass}
            value={disruption.newCapacity}
            onChange={(e) => onDisruptionChange({ newCapacity: e.target.value })}
          />
        </label>
      </div>

      {error && (
        <p className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-300">
          {error}
        </p>
      )}

      <button
        type="button"
        disabled={!scenario || loading}
        onClick={onSimulate}
        className="rounded-xl bg-indigo-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {loading ? 'Simulando…' : 'Simular y replanificar'}
      </button>
      <p className="text-[11px] leading-relaxed text-slate-500">
        Se congela lo ejecutado antes del periodo indicado y se reoptimiza el resto minimizando
        retraso con el motor RCPSP + IA.
      </p>
    </aside>
  )
}
