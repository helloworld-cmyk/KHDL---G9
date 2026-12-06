import {
  HealthResponse,
  CityMeta,
  TrafficRow,
  TrafficMeta,
  EdaItem,
  TemporalItem,
  ModelSchema,
  PredictionRequest,
  PredictionResponse,
  PipelineRunsResponse,
  GeoFeature,
  NetworkAadtFeature,
  NetworkAadtResult,
  BottleneckStationFeature,
  BottleneckCutFeature,
  BottleneckNodeFeature,
  QualityStationFeature,
  QualityCityReview,
  CityContext,
  CityContextResponse,
  CityContextResult
} from '../types';
import { API_URL, HARD_LIMIT, DEFAULT_POINT_LIMIT, NETWORK_EDGE_LIMIT } from '../config';
import { MockApi, MockHttpError, getMockCityContext } from './mockData';
import { dataFingerprint } from '../utils/formatters';

export class ApiError extends Error {
  code: string;
  status?: number;
  details?: Record<string, any>;

  constructor(code: string, message: string, status?: number, details?: Record<string, any>) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details || {};
  }
}

// Global mock state
let isMockMode = false;

export function setUseMock(val: boolean) {
  isMockMode = val;
  try {
    localStorage.setItem('traffic_aadt_use_mock', val ? '1' : '0');
  } catch { }
}

// ---- Cache gắn với data_fingerprint ----
const responseCache = new Map<string, any>();
let currentFingerprint: string | null = null;
// /health phải luôn tươi (nơi lấy fingerprint); predict/pipeline thay đổi theo thời gian
const NO_CACHE_PATHS = ['/health', '/predict', '/pipeline/runs', '/bottleneck/stations'];

export function setFingerprint(fp: string | null) {
  if (fp !== currentFingerprint) {
    responseCache.clear(); // fingerprint đổi → cache cũ vô dụng, giải phóng bộ nhớ
    currentFingerprint = fp;
  }
}

export function clearCache() {
  responseCache.clear();
}

export function getUseMock(): boolean {
  try {
    const saved = localStorage.getItem('traffic_aadt_use_mock');
    if (saved !== null) {
      return saved === '1';
    }
  } catch { }
  return isMockMode;
}

// Initialize from storage or default
try {
  const saved = localStorage.getItem('traffic_aadt_use_mock');
  if (saved !== null) {
    isMockMode = saved === '1';
  }
} catch { }

function cleanParams(params?: Record<string, any>): Record<string, string> {
  const out: Record<string, string> = {};
  if (!params) return out;
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === false) continue;
    out[k] = v === true ? 'true' : String(v);
  }
  return out;
}

async function sendRequest<T = any>(
  method: string,
  path: string,
  params?: Record<string, any>,
  body?: any
): Promise<T> {
  if (isMockMode) {
    try {
      if (path === '/health') return MockApi.health() as any;
      if (path === '/cities') return { data: MockApi.cities() } as any;
      if (path === '/traffic') {
        const res = MockApi.traffic(params as any);
        return { data: res.data, unit: res.meta.unit, total: res.meta.total } as any;
      }
      if (path === '/stats/eda') return { data: MockApi.eda(params as any) } as any;
      if (path === '/stats/temporal') return { data: MockApi.temporal(params as any) } as any;
      if (path === '/layers/network-aadt') {
        const res = MockApi.networkAadt(params as any);
        return {
          data: { features: res.features },
          total: res.total,
          returned: res.features.length,
          truncated: res.total > res.features.length
        } as any;
      }
      if (path === '/bottleneck/stations') {
        const res = MockApi.bottleneckStations(params as any);
        return {
          data: { features: res.features },
          total: res.total,
          returned: res.features.length,
          truncated: res.total > res.features.length,
          k: res.k
        } as any;
      }
      if (path === '/bottleneck/cuts') {
        const res = MockApi.bottleneckCuts(params as any);
        return {
          data: { features: res.features },
          total: res.total,
          returned: res.features.length,
          truncated: res.total > res.features.length
        } as any;
      }
      if (path === '/bottleneck/nodes') {
        const res = MockApi.bottleneckNodes(params as any);
        return {
          data: { features: res.features },
          total: res.total,
          returned: res.features.length,
          truncated: res.total > res.features.length
        } as any;
      }
      if (path.startsWith('/layers/')) {
        const name = path.split('/')[2] as 'clusters' | 'lisa' | 'graph';
        const feats = MockApi.layer(name, params as any);
        return { data: feats } as any;
      }
      if (path === '/model/schema') return MockApi.modelSchema() as any;
      if (path === '/predict') return { data: MockApi.predict(body) } as any;
      if (path === '/pipeline/runs') {
        const pRuns = MockApi.pipelineRuns(params?.limit ? Number(params.limit) : 20);
        return { data: pRuns.runs, total: pRuns.total } as any;
      }
      throw new MockHttpError(404, 'not_found', `Path not found in mock: ${path}`);
    } catch (e: any) {
      if (e instanceof MockHttpError) {
        throw new ApiError(e.code, e.message, e.status, e.details);
      }
      throw new ApiError('internal_error', e.message || 'Lỗi mock nội bộ');
    }
  }

  const query = new URLSearchParams(cleanParams(params)).toString();
  const url = `${API_URL}${path}${query ? `?${query}` : ''}`;

  // Khóa cache = fingerprint + url. Không có fingerprint thì không cache (không kiểm chứng được độ mới).
  const cacheKey =
    method === 'GET' && currentFingerprint && !NO_CACHE_PATHS.includes(path)
      ? `${currentFingerprint}|${url}`
      : null;

  if (cacheKey && responseCache.has(cacheKey)) {

    return responseCache.get(cacheKey) as T;
  }

  let res: Response;
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    res = await fetch(url, {
      method,
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json'
      },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal
    });
    clearTimeout(timer);
  } catch (err: any) {
    throw new ApiError('connection', `Không kết nối được ${url}: ${err.message || 'Lỗi mạng'}`);
  }

  let payload: any = null;
  try {
    payload = await res.json();
  } catch {
    payload = null;
  }

  if (res.status < 400) {
    if (payload === null) {
      throw new ApiError('internal_error', 'Response không phải JSON hợp lệ', res.status);
    }
    if (cacheKey) responseCache.set(cacheKey, payload);
    return payload;
  }

  const errObj = payload && typeof payload === 'object' && payload.error ? payload.error : {};
  throw new ApiError(
    errObj.code || `http_${res.status}`,
    errObj.message || `HTTP ${res.status}`,
    res.status,
    errObj.details
  );
}

/**
 * /stats/temporal returns one series per metric with `points[]` (TemporalSeries in openapi.json);
 * the dashboard draws one row per year. Rows that are already flat (mock data) pass through.
 */
export function flattenTemporal(items: any[], metric?: string): TemporalItem[] {
  if (!items.some((s) => s && Array.isArray(s.points))) return items as TemporalItem[];
  const series = items.filter((s) => s && Array.isArray(s.points) && (!metric || s.metric_type === metric));
  // the city-level series (no station, no direction), whole_road first when several remain
  const cityLevel = series.filter((s) => s.location_id == null && s.direction == null);
  const pool = cityLevel.length ? cityLevel : series;
  const chosen = pool.find((s) => s.flow_scope === 'whole_road') || pool[0];
  if (!chosen) return [];
  return chosen.points
    .filter((p: any) => p && typeof p.year === 'number')
    .sort((a: any, b: any) => a.year - b.year)
    .map((p: any) => ({
      city: chosen.city,
      metric_type: chosen.metric_type,
      year: p.year,
      n_locations: p.n_locations ?? undefined,
      median_value: p.value ?? undefined,
      base_year_index: p.base_year_index ?? undefined,
      trend: chosen.trend ?? undefined,
      theil_sen_slope: chosen.theil_sen_slope ?? undefined,
      quality_flag: chosen.quality_flags ?? null
    }));
}

function extractData<T = any>(payload: any): { data: T; meta: Record<string, any> } {
  if (!payload || typeof payload !== 'object' || !('data' in payload)) {
    throw new ApiError('internal_error', "Response thiếu trường 'data' theo hợp đồng API");
  }
  const { data, ...meta } = payload;
  return { data, meta };
}

/** Đọc GeoJSON FeatureCollection trong `data.features`; giữ nguyên geometry (có thể null). */
function extractFeatures<P = Record<string, any>>(payload: any): GeoFeature<P>[] {
  const { data } = extractData<any>(payload);
  const features = data && Array.isArray(data.features) ? data.features : Array.isArray(data) ? data : [];
  return features
    .filter((f: any) => f && f.type === 'Feature')
    .map((f: any) => ({
      type: 'Feature' as const,
      geometry: f.geometry ?? null,
      properties: (f.properties ?? {}) as P
    }));
}

export const apiClient = {
  async health(): Promise<HealthResponse> {
    const h = await sendRequest<HealthResponse>('GET', '/health');
    setFingerprint(dataFingerprint(h));
    return h
  },

  setFingerprint,
  clearCache,

  async cities(): Promise<CityMeta[]> {
    const payload = await sendRequest('GET', '/cities');
    return extractData<CityMeta[]>(payload).data;
  },

  async traffic(
    f: Record<string, any>,
    limit = DEFAULT_POINT_LIMIT,
    geometryMode = 'point'
  ): Promise<{ rows: TrafficRow[]; meta: TrafficMeta }> {
    const payload = await sendRequest('GET', '/traffic', {
      ...f,
      limit: Math.min(limit, HARD_LIMIT),
      geometry_mode: geometryMode
    });
    const { data, meta } = extractData<TrafficRow[]>(payload);

    for (const r of data) {
      if (typeof r.quality_flags === 'string') {
        r.quality_flags = r.quality_flags
          .split(/[;,]/) // DATA_DICTIONARY: flags are joined with ';'
          .map((x) => x.trim())
          .filter(Boolean);
      } else if (!Array.isArray(r.quality_flags)) {
        r.quality_flags = [];
      }
    }
    return { rows: data, meta };
  },

  async eda(f: Record<string, any>): Promise<EdaItem[]> {
    const payload = await sendRequest('GET', '/stats/eda', {
      city: f.city,
      metric_type: f.metric_type ?? f.metric,
      flow_scope: f.flow_scope ?? f.flow
    });
    return extractData<EdaItem[]>(payload).data;
  },

  async temporal(f: Record<string, any>): Promise<TemporalItem[]> {
    const metric = f.metric_type ?? f.metric;
    const payload = await sendRequest('GET', '/stats/temporal', {
      city: f.city,
      metric_type: metric
    });
    const { data } = extractData<any[]>(payload);
    return flattenTemporal(Array.isArray(data) ? data : [], metric);
  },

  async layer(name: 'clusters' | 'lisa' | 'graph', f: Record<string, any>, limit = DEFAULT_POINT_LIMIT): Promise<any[]> {
    const payload = await sendRequest('GET', `/layers/${name}`, {
      city: f.city,
      year: f.year,
      limit: Math.min(limit, HARD_LIMIT)
    });
    const { data } = extractData<any>(payload);
    const feats = data && Array.isArray(data.features) ? data.features : Array.isArray(data) ? data : [];

    return feats.map((it: any) => {
      if (it && it.type === 'Feature') {
        const props = { ...(it.properties || {}) };
        if (it.geometry?.type === 'Point' && Array.isArray(it.geometry.coordinates)) {
          if (props.lon === undefined) props.lon = it.geometry.coordinates[0];
          if (props.lat === undefined) props.lat = it.geometry.coordinates[1];
        }
        return props;
      }
      return { ...it };
    });
  },

  async modelSchema(): Promise<ModelSchema> {
    if (isMockMode) {
      return MockApi.modelSchema();
    }
    try {
      // Try to fetch from API endpoint if available or fallback
      const payload = await sendRequest('GET', '/model/schema');
      return payload;
    } catch {
      // Return realistic fallback schema
      return MockApi.modelSchema();
    }
  },

  async predict(body: PredictionRequest): Promise<PredictionResponse> {
    // console.log(body)
    const payload = await sendRequest('POST', '/predict', undefined, body);
    const { data, meta } = extractData<PredictionResponse>(payload);
    return { ...meta, ...data };
  },

  async pipelineRuns(limit = 20): Promise<PipelineRunsResponse> {
    const payload = await sendRequest('GET', '/pipeline/runs', { limit });
    const { data } = extractData<any[]>(payload);
    return {
      runs: data,
      total: payload.total ?? data.length,
      returned: payload.returned ?? data.length
    };
  },

  /** F1 (7.8): mọi cạnh của mạng `drive`, kèm dự báo và khoảng 80% (CQR). */
  async networkAadt(city: string, limit = NETWORK_EDGE_LIMIT): Promise<NetworkAadtResult> {
    const payload = await sendRequest('GET', '/layers/network-aadt', {
      city,
      limit: Math.min(limit, NETWORK_EDGE_LIMIT)
    });
    const features = extractFeatures<NetworkAadtFeature['properties']>(payload);
    return {
      features,
      total: typeof payload?.total === 'number' ? payload.total : features.length,
      truncated: Boolean(payload?.truncated)
    };
  },

  /** F5 (7.1): trạm-năm của một thành phố kèm mức tin cậy và cờ cần kiểm tra. */
  async qualityStations(params: {
    city: string;
    year?: number | null;
    limit?: number;
  }): Promise<{ features: QualityStationFeature[]; total: number; truncated: boolean }> {
    const payload = await sendRequest('GET', '/quality/stations', {
      city: params.city,
      year: params.year ?? undefined,
      limit: Math.min(params.limit ?? DEFAULT_POINT_LIMIT, HARD_LIMIT)
    });
    return {
      features: extractFeatures(payload),
      total: payload.total ?? 0,
      truncated: Boolean(payload.truncated)
    };
  },

  /** F5 (7.1): tóm tắt theo thành phố và năm (city_review.csv). */
  async qualityCities(year?: number | null): Promise<QualityCityReview[]> {
    const payload = await sendRequest('GET', '/quality/cities', { year: year ?? undefined });
    return Array.isArray(payload?.data) ? payload.data : [];
  },

  /** F8 M1 (7.3): V/C ở trạm; `k` do người dùng chọn thì backend tính lại V/C và xếp hạng. */
  async bottleneckStations(params: {
    city: string;
    year?: number | null;
    k?: number | null;
    limit?: number;
  }): Promise<{ features: BottleneckStationFeature[]; total: number; k: number | null }> {
    const payload = await sendRequest('GET', '/bottleneck/stations', {
      city: params.city,
      year: params.year ?? undefined,
      k: params.k ?? undefined,
      limit: Math.min(params.limit ?? DEFAULT_POINT_LIMIT, HARD_LIMIT)
    });
    return {
      features: extractFeatures(payload),
      total: payload.total ?? 0,
      k: payload.k ?? params.k ?? null
    };
  },

  /** F8 M2/M2b (7.3): các phần tử của lát cắt nhỏ nhất, kèm hình học khi artifact có. */
  async bottleneckCuts(params: {
    city: string;
    bien_the?: 'chi_doan' | 'co_nut' | null;
    limit?: number;
  }): Promise<{ features: BottleneckCutFeature[]; total: number }> {
    const payload = await sendRequest('GET', '/bottleneck/cuts', {
      city: params.city,
      bien_the: params.bien_the ?? undefined,
      limit: Math.min(params.limit ?? DEFAULT_POINT_LIMIT, HARD_LIMIT)
    });
    return { features: extractFeatures(payload), total: payload.total ?? 0 };
  },

  /** F8 M3 (7.3): nút có đèn, xếp theo Y giảm dần; gồm cả nút cổ chai ẩn. */
  async bottleneckNodes(params: {
    city: string;
    limit?: number;
  }): Promise<{ features: BottleneckNodeFeature[]; total: number; truncated: boolean }> {
    const payload = await sendRequest('GET', '/bottleneck/nodes', {
      city: params.city,
      limit: Math.min(params.limit ?? DEFAULT_POINT_LIMIT, HARD_LIMIT)
    });
    return {
      features: extractFeatures(payload),
      total: payload.total ?? 0,
      truncated: Boolean(payload.truncated)
    };
  },

  /**
   * TI-3.2: GET /api/v1/context/cities?city=<city>
   *
   *   - Mock mode → trả mock, usedFallback = true, fallbackReason = 'mock_mode'
   *   - Backend thật mà lỗi (503, mạng, timeout, …) → data = null kèm lý do; không thay bằng
   *     số mẫu, để màn hình không hiện số giả như số thật.
   *
   * Không bao giờ throw: màn hình không bao giờ crash vì thiếu dữ liệu.
   */
  async cityContext(city: string): Promise<CityContextResult> {
    // --- Mock mode ---
    if (isMockMode) {
      const mock = getMockCityContext(city);
      return { data: mock, usedFallback: true, fallbackReason: 'mock_mode' };
    }

    // --- Live mode với fallback ---
    try {
      const payload = await sendRequest<CityContextResponse>('GET', '/context/cities', { city });
      const found = payload.data?.find((c) => c.city === city) ?? payload.data?.[0] ?? null;
      return { data: found, usedFallback: false };
    } catch (err: any) {
      // err.status = 503 → backend chưa sẵn sàng (artifact_unavailable)
      // err.code = 'connection' → không kết nối được
      const reason: CityContextResult['fallbackReason'] =
        err?.status === 503 ? 'api_503'
          : err?.code === 'connection' ? 'network_error'
            : err?.name === 'AbortError' ? 'timeout'
              : `http_${err?.status ?? 'unknown'}`;
      return { data: null, usedFallback: true, fallbackReason: reason };
    }
  }
};
