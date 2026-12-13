export interface Stage {
  id: string
  name: string
  base_duration: number
  required_resource: string
  base_waste_rate: number
  previous_stage_id: string | null
}

export interface Resource {
  id: string
  name: string
  capacity_per_period: number
}

export interface Scenario {
  name: string
  description: string
  target_demand: number
  resources: Resource[]
  stages: Stage[]
}

export interface ScheduledStage {
  stage_id: string
  resource_id: string
  start: number
  end: number
  duration: number
  frozen: boolean
}

export interface Plan {
  makespan: number
  target_demand: number
  objective: number
  feasible: boolean
  warnings: string[]
  schedule: ScheduledStage[]
}

export interface Bottleneck {
  resource_id: string | null
  name: string | null
  utilization: number
}

export interface AIAdjusted {
  makespan: number
  delta_vs_deterministic: number
  simulated_mean: number
  simulated_p50: number
  simulated_p90: number
  simulated_std: number
  schedule: ScheduledStage[]
}

export interface Sensitivity {
  n_simulations: number
  deadline: number
  on_time_probability: number
  expected_waste_rate: number
  bottleneck: Bottleneck
  deterministic: { makespan: number }
  ai_adjusted: AIAdjusted
  makespans: number[]
}

export interface PlanResponse {
  plan: Plan
  sensitivity: Sensitivity
}

export interface Disruption {
  start_period: number
  stage_id: string
  delay_factor: number
  new_resource_capacity: number | null
}

export interface ReplanKpis {
  makespan_before: number
  makespan_after: number
  makespan_delta: number
  makespan_delta_pct: number
  utilization_before: Record<string, number>
  utilization_after: Record<string, number>
  utilization_delta: Record<string, number>
  bottleneck_before: string | null
  bottleneck_after: string | null
}

export interface ReplanResponse {
  before: Plan
  after: Plan
  kpis: ReplanKpis
}

export interface PlanRequestPayload {
  stages: Stage[]
  resources: Resource[]
  target_demand: number
  n_simulations: number
  seed?: number
}

export interface ReplanRequestPayload {
  stages: Stage[]
  resources: Resource[]
  target_demand: number
  base_plan: Plan
  disruption: Disruption
  penalty_weight: number
}

export interface DisruptionForm {
  stageId: string
  startPeriod: number
  delayFactor: number
  newCapacity: string
}
