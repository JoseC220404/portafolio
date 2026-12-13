import type {
  PlanRequestPayload,
  PlanResponse,
  ReplanRequestPayload,
  ReplanResponse,
  Scenario,
} from './types'

const BASE_URL =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ??
  'http://localhost:8000/api'

export const API_URL = BASE_URL

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, init)
  } catch {
    throw new Error(`No se pudo conectar con ${BASE_URL}. ¿Está uvicorn activo?`)
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const detail =
      body && typeof body === 'object' && 'detail' in body
        ? String((body as { detail: unknown }).detail)
        : `HTTP ${response.status}`
    throw new Error(detail)
  }
  return body as T
}

const jsonInit = (method: string, payload: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(payload),
})

export const fetchDefaultScenario = (): Promise<Scenario> =>
  request<Scenario>('/default-scenario')

export const postPlan = (payload: PlanRequestPayload): Promise<PlanResponse> =>
  request<PlanResponse>('/plan', jsonInit('POST', payload))

export const postReplan = (payload: ReplanRequestPayload): Promise<ReplanResponse> =>
  request<ReplanResponse>('/replan', jsonInit('POST', payload))
