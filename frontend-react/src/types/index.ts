export interface Capabilities {
  traffic?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  eda?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  temporal?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  spatial?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  graph?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  predict?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  quality?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  network_aadt?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  context?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  bottleneck?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  bottleneck_nodes?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
  placement?: boolean | { available?: boolean; enabled?: boolean; reason?: string };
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
  /** F1: lớp "AADT toàn mạng" trên tab Bản đồ (7.8). */
  show_network: boolean;
  limit: number;
}

// ---- GeoJSON dùng chung cho các lớp mở rộng (F1, F8) ----

export interface GeoJsonGeometry {
  type: string;
  coordinates: any;
}

export interface GeoFeature<P = Record<string, any>> {
  type: 'Feature';
  geometry: GeoJsonGeometry | null;
  properties: P;
}

/** F1 /layers/network-aadt: một cạnh của outputs/network_aadt/<city>.parquet (7.8). */
export interface NetworkAadtProperties {
  edge_id: string;
  osm_type: string | null;
  /** false = loại đường dưới ngưỡng số máy đếm: không dự báo, tô xám. */
  trong_pham_vi: boolean;
  predicted_aadt: number | null;
  q10: number | null;
  q90: number | null;
  model_version: string | null;
}

export type NetworkAadtFeature = GeoFeature<NetworkAadtProperties>;

/** Trả về của /layers/network-aadt: trang đầu có thể bị cắt theo `limit` của backend. */
export interface NetworkAadtResult {
  features: NetworkAadtFeature[];
  total: number;
  truncated: boolean;
}

/** F8 /bottleneck/stations: một dòng của vc_stations.parquet (7.3 M1). */
export interface BottleneckStationProperties {
  city: string;
  location_id: string;
  year: number;
  metric_type: string;
  direction: string;
  flow_scope: string;
  osm_type: string | null;
  edge_id: string | null;
  lanes_used: number | null;
  lanes_imputed: boolean | null;
  capacity_vph: number | null;
  k: number | null;
  peak_vph: number | null;
  vc_doan: number | null;
  co_den: boolean | null;
  vc_co_den: number | null;
  vc_rank_city: number | null;
  lon: number | null;
  lat: number | null;
}

export type BottleneckStationFeature = GeoFeature<BottleneckStationProperties>;

/** F8 /bottleneck/cuts: một phần tử (cạnh hoặc nút) của lát cắt nhỏ nhất (7.3 M2/M2b). */
export interface BottleneckCutProperties {
  city: string;
  cut_id: string;
  zone_pair: string;
  bien_the: 'chi_doan' | 'co_nut';
  edge_id: string | null;
  node_id: string | null;
  osm_type: string | null;
  bridge: boolean | null;
  tunnel: boolean | null;
  capacity_vph: number | null;
  has_counter: boolean | null;
  observed_peak_vph: number | null;
}

export type BottleneckCutFeature = GeoFeature<BottleneckCutProperties>;

/** F8 M3 /bottleneck/nodes: một nút có đèn của outputs/bottleneck/nodes.parquet (7.3). */
export interface BottleneckNodeProperties {
  city: string;
  node_id: string;
  node_type: string | null;
  n_pha: number | null;
  /** Tổng tỷ số lưu lượng tới hạn Y của các pha; quá tải khi Y > 1 − L/C. */
  y_critical: number | null;
  /** Y tính bằng biên dưới q10 của F1 (lọc nhiễu); null khi nguồn là lưu lượng đo thật. */
  y_critical_q10: number | null;
  max_vc_doan_vao: number | null;
  nguon_luu_luong: 'do_that' | 'f1';
  /** 'chac' = quá tải cả theo q10; 'co_the' = chỉ quá tải theo dự báo trung tâm. */
  nut_co_chai_an: 'chac' | 'co_the' | null;
  lon: number | null;
  lat: number | null;
}

export type BottleneckNodeFeature = GeoFeature<BottleneckNodeProperties>;
