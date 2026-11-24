export interface Capabilities {
  traffic?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  eda?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  temporal?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  spatial?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  graph?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  predict?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  [key: string]: any;
}

export interface NewDataItem {
  city: string;
  year: number;
  layer1_rows?: number;
}

export interface MissingArtifact {
  name: string;
  team: number;
  path: string;
  capability: string;
  message: string;
  reason: string;
}

export interface HealthResponse {
  status: string;
  data_version?: string;
  data_fingerprint?: string | null;
  rows_loaded?: number;
  cities_loaded?: number;
  model_loaded?: boolean;
  capabilities?: Capabilities;
  last_updated?: string | null;
  pipeline_status?: 'success' | 'failed' | 'no_new_data' | string | null;
  pipeline_run_id?: string | null;
  missing_artifacts?: MissingArtifact[];
  new_data?: NewDataItem[] | null;
}

export interface CityMeta {
  city: string;
  country?: string;
  year_min: number;
  year_max: number;
  /** Các năm thật sự có dữ liệu (có thể thưa, ví dụ [2019, 2025]). */
  years?: number[];
  n_locations?: number;
  metric_types: string[];
  data_kinds?: string[];
  ml_label_ok_rate?: number;
  center?: [number, number] | null; // [lon, lat]
  warning?: string | null;
}

export interface TrafficRow {
  city: string;
  year: number;
  location_id: string;
  direction?: string;
  metric_type: string;
  value: number;
  unit?: string;
  data_kind: string;
  flow_scope: string;
  osm_type: string;
  osm_lanes?: number | null;
  osm_maxspeed?: number | null;
  osm_oneway_implied?: boolean | null;
  osm_match_status?: string | null;
  quality_flags?: string[] | string | null;
  ml_label_ok: boolean;
  lon: number;
  lat: number;
  // Merged layer properties:
  cluster_id?: number | null;
  cluster_method?: string | null;
  lisa_quadrant?: 'HH' | 'LL' | 'HL' | 'LH' | 'Not Significant' | string | null;
  lisa_p_value?: number | null;
  lisa_q_value?: number | null;
  significance?: boolean | null;
  betweenness?: number | null;
  degree?: number | null;
  closeness?: number | null;
  density?: number | null;
  [key: string]: any;
}

export interface TrafficMeta {
  api_version?: string;
  data_version?: string;
  unit?: string;
  generated_at?: string;
  count?: number;
  [key: string]: any;
}

export interface EdaItem {
  osm_type: string;
  n: number;
  min?: number;
  median?: number;
  mean?: number;
  std?: number;
  p10?: number;
  p25?: number;
  p75?: number;
  p90?: number;
  missing_rate?: number;
  data_kind_breakdown?: Record<string, number>;
  [key: string]: any;
}

export interface TemporalItem {
  city: string;
  metric_type: string;
  year: number;
  n_locations?: number;
  median_value?: number;
  mean_value?: number;
  base_year_index?: number;
  trend?: string;
  theil_sen_slope?: number;
  quality_flag?: string | null;
  [key: string]: any;
}

export interface SchemaField {
  type: 'str' | 'int' | 'float' | 'bool';
  required?: boolean;
  allowed?: (string | number)[];
  min?: number;
  max?: number;
  unit?: string;
}

export interface ModelSchema {
  model_version?: string;
  target?: string;
  target_unit?: string;
  data_version?: string;
  trained_at?: string;
  fields: Record<string, SchemaField>;
}

export interface PredictionRequest {
  city: string;
  year: number;
  osm_type: string;
  flow_scope: string;
  lon: number;
  lat: number;
  direction: null;
  osm_lanes?: number | null;
  osm_maxspeed?: number | null;
  osm_oneway_implied?: boolean | null;
  [key: string]: any;
}

export interface PredictionResponse {
  predicted_aadt: number;
  unit?: string;
  model_version?: string;
  reference_interval?: [number, number] | any;
  warnings?: string[];
  [key: string]: any;
}

export interface PipelineStep {
  name: string;
  status: 'success' | 'failed' | 'skipped' | 'not_run' | string;
  seconds: number;
  message?: string | null;
}

export interface PipelineQualityProblem {
  file: string;
  problems: string[];
}

export interface PipelineQuality {
  files_checked: number;
  files_rejected: number;
  problems?: PipelineQualityProblem[];
}

export interface PipelineRunModel {
  trained?: boolean;
  promoted?: boolean;
  model_version?: string;
  mae_new?: number | null;
  mae_current?: number | null;
  reason?: 'first_model' | 'better_mae' | 'not_better' | string | null;
}

export interface PipelineRunData {
  fingerprint?: string;
  rows_clean?: number;
  cities?: number;
  year_max?: number;
}

export interface PipelineRun {
  run_id: string;
  started_at: string;
  finished_at: string;
  status: 'success' | 'failed' | 'no_new_data' | string;
  release?: number | null;
  release_id?: string | null;
  failed_step?: string | null;
  error?: string | null;
  steps?: PipelineStep[];
  new_data?: NewDataItem[] | null;
  quality?: PipelineQuality | null;
  data?: PipelineRunData | null;
  model?: PipelineRunModel | null;
}

export interface PipelineRunsResponse {
  runs: PipelineRun[];
  total: number;
  returned?: number;
}

export interface FilterState {
  city: string;
  year: number;
  metric: string;
  flow: string | null; // null = all
  ml_only: boolean;
  show_points: boolean;
  show_cluster: boolean;
  show_lisa: boolean;
  show_graph: boolean;
  limit: number;
}
