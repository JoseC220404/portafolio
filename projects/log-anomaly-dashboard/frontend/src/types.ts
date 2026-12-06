export interface Health {
  status: string;
  levels: string[];
  alerts_per_day: number;
  dataset_start: string | null;
  dataset_end: string | null;
}

export interface FeatureContribution {
  feature: string;
  contribution: number;
  value: number;
  reference: number;
}

export interface GroundTruth {
  is_injected: boolean;
  kinds: string;
  note: string;
}

export interface AnomalySummary {
  window_id: string;
  level: "entity" | "global";
  entity: string;
  window_start: string;
  score: number;
  daily_rank: number;
  is_alert: boolean;
  static_alert: boolean;
  threshold: number;
  n_requests: number;
  ratio_4xx: number;
  ratio_5xx: number;
  ip_rate_ratio: number | null;
  path_entropy: number | null;
  ground_truth: GroundTruth;
  top_features: FeatureContribution[];
}

export interface AnomalyListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AnomalySummary[];
}

export interface RequestRecord {
  request_id: string;
  timestamp: string;
  ip: string;
  method: string;
  path: string;
  status: number;
  latency_ms: number;
  response_bytes: number;
  user_agent: string;
  scenario: string;
}

export interface AnomalyDetail extends AnomalySummary {
  window_end: string;
  features: Record<string, number>;
  linked_requests: RequestRecord[];
  request_count: number;
}

export interface SeriesPoint {
  window_start: string;
  n_requests: number;
  score: number;
  daily_rank: number;
  is_alert: boolean;
  static_alert: boolean;
  is_injected: boolean;
  injected_kinds: string;
}

export interface SeriesResponse {
  count: number;
  start: string | null;
  end: string | null;
  threshold: number;
  alerts_per_day: number;
  items: SeriesPoint[];
}

export interface DailyAlertCount {
  day: string;
  alerts: number;
}

export interface LevelMetrics {
  level: string;
  n_windows: number;
  n_alerts_topk: number;
  alerts_per_day_actual: number;
  n_static_alerts: number;
  n_injected: number;
  injected_detected_topk: number;
  recall_topk: number | null;
  threshold: number;
  n_features: number;
  scenarios: string[];
  scenarios_detected_topk: string[];
  daily_alert_counts: DailyAlertCount[];
  score_stats: Record<string, number>;
  model_params: Record<string, string | number>;
}

export interface MetricsResponse {
  alerts_per_day: number;
  n_events: number;
  date_range: { start: string | null; end: string | null; days: number };
  levels: Record<string, LevelMetrics>;
  scenarios: string[];
  evaluation: unknown;
  score_note: string;
}

export interface AnomalyFilters {
  level: "entity" | "global" | "both";
  day: string;
  scenario: string;
  alertOnly: boolean;
  sort: "score" | "time";
}
