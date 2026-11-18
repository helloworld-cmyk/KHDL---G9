import type { City, EdaRow, HealthInfo, LayerPoint, TemporalSeries, TrafficFilters, TrafficMeta, TrafficRow } from './types'

const BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ?? '/api/v1'

export class ApiError extends Error {
  code: string
  status: number

  constructor(code: string, message: string, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

const FRIENDLY_ERRORS: Record<string, string> = {
  connection: 'Không kết nối được máy chủ dữ liệu.',
  artifact_unavailable: 'Dữ liệu cho mục này chưa sẵn sàng.',
  model_not_loaded: 'Dịch vụ dự báo chưa sẵn sàng.',
  invalid_filter: 'Bộ lọc chưa hợp lệ.',
  city_not_found: 'Không tìm thấy thành phố.',
  location_not_found: 'Không tìm thấy điểm đo.',
  limit_too_large: 'Số điểm vượt giới hạn cho phép.',
  invalid_prediction_input: 'Thông tin dự báo chưa hợp lệ.',
  not_found: 'Không tìm thấy dữ liệu cho lựa chọn này.',
}

const friendlyError = (code: string): string =>
  FRIENDLY_ERRORS[code] ?? 'Không tải được dữ liệu.'

type ParamValue = string | number | boolean | null | undefined

async function request<T>(
  path: string,
  params?: Record<string, ParamValue>,
  signal?: AbortSignal,
): Promise<T> {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const url = `${BASE}${path}${search.size ? `?${search.toString()}` : ''}`
  let res: Response
  try {
    res = await fetch(url, { signal })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('connection', 'Không kết nối được máy chủ dữ liệu. Kiểm tra backend rồi thử lại.')
  }
  let body: unknown = null
  try {
    body = await res.json()
  } catch {
    body = null
  }
  if (!res.ok) {
    const detail = body as { error?: { code?: string; message?: string } } | null
    const code = detail?.error?.code ?? `http_${res.status}`
    throw new ApiError(code, friendlyError(code), res.status)
  }
  return body as T
}

export async function getHealth(signal?: AbortSignal): Promise<HealthInfo> {
  return request<HealthInfo>('/health', undefined, signal)
}

export async function getCities(signal?: AbortSignal): Promise<City[]> {
  const body = await request<{ data: City[] }>('/cities', undefined, signal)
  return body.data
}

interface RawTrafficRow {
  city: string
  year: number
  location_id: string
  direction?: string
  metric_type: string
  value: number | null
  unit?: string
  data_kind?: string
  flow_scope?: string
  osm_type?: string | null
  osm_lanes?: number | null
  osm_maxspeed?: number | null
  osm_match_status?: string | null
  ml_label_ok?: boolean
  quality_flags?: string | string[] | null
  lon?: number | null
  lat?: number | null
}

const parseFlags = (value: RawTrafficRow['quality_flags']): string[] => {
  if (Array.isArray(value)) return value
  if (typeof value !== 'string' || !value) return []
  return value
    .split(/[;,]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

const normalizeRow = (row: RawTrafficRow): TrafficRow | null => {
  const value = Number(row.value)
  const lon = Number(row.lon)
  const lat = Number(row.lat)
  if (!Number.isFinite(value) || value <= 0 || !Number.isFinite(lon) || !Number.isFinite(lat)) {
    return null
  }
  return {
    city: row.city,
    year: Number(row.year),
    location_id: String(row.location_id),
    direction: row.direction ?? '',
    metric_type: row.metric_type,
    value,
    unit: row.unit,
    data_kind: row.data_kind ?? 'unknown',
    flow_scope: row.flow_scope ?? 'unknown',
    osm_type: row.osm_type ?? null,
    osm_lanes: row.osm_lanes ?? null,
    osm_maxspeed: row.osm_maxspeed ?? null,
    osm_match_status: row.osm_match_status ?? null,
    ml_label_ok: Boolean(row.ml_label_ok),
    quality_flags: parseFlags(row.quality_flags),
    lon,
    lat,
  }
}

export async function getTraffic(
  filters: TrafficFilters,
  limit: number,
  signal?: AbortSignal,
): Promise<{ rows: TrafficRow[]; meta: TrafficMeta }> {
  const body = await request<{ data: RawTrafficRow[]; unit?: string; data_version?: string }>(
    '/traffic',
    {
      city: filters.city,
      year: filters.year,
      metric_type: filters.metric,
      flow_scope: filters.flow || undefined,
      ml_only: filters.clean ? true : undefined,
      limit,
      geometry_mode: 'point',
    },
    signal,
  )
  const rows = (body.data ?? [])
    .map(normalizeRow)
    .filter((row): row is TrafficRow => row !== null)
  return { rows, meta: { unit: body.unit, data_version: body.data_version } }
}

interface GeoFeature {
  geometry?: { coordinates?: [number, number] }
  properties?: Record<string, unknown>
}

export async function getLayer(
  name: 'clusters' | 'lisa' | 'graph',
  city: string,
  year: number,
  limit: number,
  signal?: AbortSignal,
): Promise<LayerPoint[]> {
  const body = await request<{ data: { features?: GeoFeature[] } | Record<string, unknown>[] }>(
    `/layers/${name}`,
    { city, year, limit },
    signal,
  )
  const data = body.data
  const features: Array<GeoFeature | Record<string, unknown>> = Array.isArray(data)
    ? data
    : data.features ?? []
  return features
    .map((feature) => {
      const hasProperties = 'properties' in feature
      const props = (hasProperties ? feature.properties : feature) as Record<string, unknown>
      const coords = hasProperties
        ? (feature as GeoFeature).geometry?.coordinates
        : undefined
      const lon = Number(props.lon ?? coords?.[0])
      const lat = Number(props.lat ?? coords?.[1])
      if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null
      return { ...props, lon, lat } as LayerPoint
    })
    .filter((point): point is LayerPoint => point !== null)
}

export async function getEda(
  filters: TrafficFilters,
  signal?: AbortSignal,
): Promise<EdaRow[]> {
  const body = await request<{ data: EdaRow[] }>(
    '/stats/eda',
    { city: filters.city, metric_type: filters.metric, flow_scope: filters.flow || undefined },
    signal,
  )
  return body.data
}

export async function getTemporal(
  filters: TrafficFilters,
  signal?: AbortSignal,
): Promise<TemporalSeries[]> {
  const body = await request<{ data: TemporalSeries[] }>(
    '/stats/temporal',
    { city: filters.city, metric_type: filters.metric },
    signal,
  )
  return body.data
}
