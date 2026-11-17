export interface City {
  city: string
  country: string
  year_min: number
  year_max: number
  years: number[]
  n_locations: number
  metric_types: string[]
  data_kinds: string[]
  ml_label_ok_rate: number | null
  center: [number, number] | null
  warning?: string | null
}

export interface HealthInfo {
  status: string
  api_version: string
  data_version: string
  rows_loaded: number
  cities_loaded: number
  model_loaded: boolean
  capabilities: Record<string, boolean>
  missing_artifacts?: Array<{ capability?: string; name?: string; reason?: string }>
}

export interface TrafficRow {
  city: string
  year: number
  location_id: string
  direction: string
  metric_type: string
  value: number
  unit?: string
  data_kind: string
  flow_scope: string
  osm_type: string | null
  osm_lanes: number | null
  osm_maxspeed: number | null
  osm_match_status: string | null
  ml_label_ok: boolean
  quality_flags: string[]
  lon: number
  lat: number
}

export interface TrafficMeta {
  unit?: string
  data_version?: string
  generated_at?: string
}

export interface LayerPoint {
  location_id: string
  lon: number
  lat: number
  cluster_id?: number | null
  cluster_method?: string
  lisa_quadrant?: string | null
  lisa_p_value?: number | null
  lisa_q_value?: number | null
  betweenness?: number | null
  degree?: number | null
  closeness?: number | null
  density?: number | null
  [key: string]: unknown
}

export interface TrafficFilters {
  city: string
  year: number
  metric: string
  flow: string
  clean: boolean
}

export interface EdaRow {
  city: string
  metric_type: string
  flow_scope: string
  osm_type: string | null
  year_window: string
  n_locations: number
  n_observations: number
  mean: number
  median: number
  iqr: number
  p10: number
  p90: number
  missing_lanes_rate: number
  missing_maxspeed_rate: number
}

export interface TemporalPoint {
  year: number
  value: number
  base_year_index: number
  n_locations: number
}

export interface TemporalSeries {
  city: string
  location_id: string | null
  metric_type: string
  direction: string | null
  points: TemporalPoint[]
  trend?: string
  theil_sen_slope?: number
  mann_kendall_p_value?: number
  quality_flags?: string[]
}

export type TabKey = 'overview' | 'map' | 'compare' | 'health'
