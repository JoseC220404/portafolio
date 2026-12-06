import type {
  AnomalyDetail,
  AnomalyFilters,
  AnomalyListResponse,
  Health,
  MetricsResponse,
  SeriesResponse,
} from "./types";

const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://127.0.0.1:8000";

type Params = Record<string, string | number | boolean | undefined>;

async function get<T>(path: string, params?: Params): Promise<T> {
  const query = new URLSearchParams();
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") query.set(key, String(value));
    }
  }
  const suffix = query.size ? `?${query.toString()}` : "";
  const response = await fetch(`${API_URL}${path}${suffix}`);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`${response.status} ${response.statusText}: ${text}`);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<Health> {
  return get<Health>("/health");
}

export function fetchMetrics(): Promise<MetricsResponse> {
  return get<MetricsResponse>("/metrics");
}

export function fetchSeries(): Promise<SeriesResponse> {
  return get<SeriesResponse>("/series");
}

export function fetchAnomalies(
  filters: AnomalyFilters,
  limit = 200,
): Promise<AnomalyListResponse> {
  const params: Params = {
    level: filters.level,
    scenario: filters.scenario || undefined,
    alert_only: filters.alertOnly,
    sort: filters.sort,
    limit,
  };
  if (filters.day) {
    params.start = `${filters.day}T00:00:00`;
    params.end = `${filters.day}T23:59:59`;
  }
  return get<AnomalyListResponse>("/anomalies", params);
}

export function fetchAnomalyDetail(windowId: string): Promise<AnomalyDetail> {
  return get<AnomalyDetail>(`/anomalies/${encodeURIComponent(windowId)}`);
}

export { API_URL };
