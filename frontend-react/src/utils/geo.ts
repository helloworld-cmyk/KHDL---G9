import type { GeoJsonGeometry, NetworkAadtFeature } from '../types';

/** Điểm [lon, lat] hợp lệ. */
export function isLonLat(p: any): p is [number, number] {
  return Array.isArray(p) && p.length >= 2 && Number.isFinite(p[0]) && Number.isFinite(p[1]);
}

const toLatLng = (p: [number, number]): [number, number] => [p[1], p[0]];

/**
 * Chuyển geometry GeoJSON (EPSG:4326) thành các đường cho Leaflet: mỗi đường là
 * mảng [lat, lon]. Hỗ trợ LineString, MultiLineString và Polygon (vẽ viền).
 */
export function geometryLines(geometry: GeoJsonGeometry | null | undefined): [number, number][][] {
  if (!geometry || !geometry.coordinates) return [];
  const { type, coordinates } = geometry;

  if (type === 'LineString') {
    const line = (coordinates as any[]).filter(isLonLat).map(toLatLng);
    return line.length >= 2 ? [line] : [];
  }
  if (type === 'MultiLineString') {
    return (coordinates as any[][])
      .map((line) => line.filter(isLonLat).map(toLatLng))
      .filter((line) => line.length >= 2);
  }
  if (type === 'Polygon') {
    return (coordinates as any[][])
      .map((ring) => ring.filter(isLonLat).map(toLatLng))
      .filter((ring) => ring.length >= 2);
  }
  return [];
}

/** Điểm của geometry Point (dùng cho nút giao của lát cắt). */
export function geometryPoint(geometry: GeoJsonGeometry | null | undefined): [number, number] | null {
  if (!geometry || geometry.type !== 'Point' || !isLonLat(geometry.coordinates)) return null;
  return toLatLng(geometry.coordinates as [number, number]);
}

/** Màu cạnh nằm ngoài phạm vi model (7.8): tô xám, không dự báo. */
export const NETWORK_OUT_OF_SCOPE_COLOR = '#94a3b8';

/**
 * F1: độ phủ thực của khoảng 80% khi chia theo ô không gian 5 km (spatial CV,
 * `outputs/network_aadt/danh_gia.csv`). G2 28/11 đặt ngưỡng 75–85% → 78,45% đạt.
 */
export const NETWORK_COVERAGE_PCT = 78.45;
/** Ngưỡng G2: loại đường có độ phủ spatial dưới 75% bị đánh dấu "khoảng kém tin cậy". */
export const NETWORK_COVERAGE_THRESHOLD_PCT = 75;
/** Màu viền của loại đường kém tin cậy; khác màu xám của cạnh ngoài phạm vi. */
export const NETWORK_LOW_CONFIDENCE_COLOR = '#7c3aed';
/** Viền của cạnh `do_tin_cay_thap` (dự báo điểm của loại đường hay lệch khỏi khoảng 80%). */
export const NETWORK_LOW_POINT_COLOR = '#64748b';

/**
 * Loại đường có độ phủ spatial dưới 75% (quyết định G2 của F1 ngày 28/11):
 * service 60,50%, trunk_link 68,25%, primary_link 70,99%. Vẫn trong phạm vi model
 * (có dự báo) nhưng khoảng 80% kém tin cậy hơn phần còn lại.
 */
export const NETWORK_LOW_CONFIDENCE_COVERAGE: Record<string, number> = {
  service: 60.5,
  trunk_link: 68.25,
  primary_link: 70.99
};

export const NETWORK_LOW_CONFIDENCE_TYPES = Object.keys(NETWORK_LOW_CONFIDENCE_COVERAGE);

/** true khi loại đường của cạnh F1 nằm trong nhóm "khoảng kém tin cậy". */
export function isNetworkLowConfidenceType(osmType: string | null | undefined): boolean {
  return osmType != null && osmType in NETWORK_LOW_CONFIDENCE_COVERAGE;
}

/** Độ phủ spatial của một loại đường kém tin cậy; null nếu loại đường không thuộc nhóm. */
export function networkLowConfidenceCoverage(osmType: string | null | undefined): number | null {
  if (osmType == null) return null;
  const value = NETWORK_LOW_CONFIDENCE_COVERAGE[osmType];
  return value ?? null;
}

const STOPS: [number, number, number][] = [
  [37, 99, 235], // xanh dương: AADT thấp
  [245, 158, 11], // hổ phách
  [220, 38, 38] // đỏ: AADT cao
];

function mix(a: [number, number, number], b: [number, number, number], t: number): [number, number, number] {
  return [
    Math.round(a[0] + (b[0] - a[0]) * t),
    Math.round(a[1] + (b[1] - a[1]) * t),
    Math.round(a[2] + (b[2] - a[2]) * t)
  ];
}

/** Dải giá trị dự báo của lớp F1; thang log vì AADT trải rất rộng. */
export function networkDomain(features: NetworkAadtFeature[]): [number, number] {
  const values = features
    .filter((f) => f.properties.trong_pham_vi && f.properties.predicted_aadt != null)
    .map((f) => Number(f.properties.predicted_aadt))
    .filter((v) => Number.isFinite(v) && v > 0);
  if (!values.length) return [1000, 100000];
  const min = Math.min(...values);
  const max = Math.max(...values);
  return min === max ? [min * 0.9, max * 1.1] : [min, max];
}

/** Màu cạnh F1: xanh dương → hổ phách → đỏ, thang log10. */
export function networkColor(value: number | null | undefined, domain: [number, number]): string {
  if (value === null || value === undefined || !Number.isFinite(value) || value <= 0) {
    return NETWORK_OUT_OF_SCOPE_COLOR;
  }
  const [min, max] = domain;
  const lo = Math.log10(Math.max(1, min));
  const hi = Math.log10(Math.max(1, max));
  const t = hi > lo ? Math.max(0, Math.min(1, (Math.log10(value) - lo) / (hi - lo))) : 0.5;
  const segment = t < 0.5 ? 0 : 1;
  const local = segment === 0 ? t / 0.5 : (t - 0.5) / 0.5;
  const [r, g, b] = mix(STOPS[segment], STOPS[segment + 1], local);
  return `rgb(${r}, ${g}, ${b})`;
}

export interface NetworkStats {
  total: number;
  inScope: number;
  outOfScope: number;
  /** Cạnh trong phạm vi thuộc loại đường có độ phủ spatial < 75% ("khoảng kém tin cậy"). */
  lowConfidence: number;
  withoutGeometry: number;
  min: number;
  max: number;
  /** Trung vị độ rộng khoảng 80% (q90 − q10), xe/ngày. */
  medianInterval: number | null;
}

export function networkStats(features: NetworkAadtFeature[]): NetworkStats {
  const [min, max] = networkDomain(features);
  let inScope = 0;
  let lowConfidence = 0;
  let withoutGeometry = 0;
  const widths: number[] = [];

  for (const f of features) {
    const p = f.properties;
    if (p.trong_pham_vi) {
      inScope += 1;
      if (isNetworkLowConfidenceType(p.osm_type)) lowConfidence += 1;
      if (p.q10 != null && p.q90 != null) widths.push(Number(p.q90) - Number(p.q10));
    }
    if (!geometryLines(f.geometry).length) withoutGeometry += 1;
  }
  widths.sort((a, b) => a - b);

  return {
    total: features.length,
    inScope,
    outOfScope: features.length - inScope,
    lowConfidence,
    withoutGeometry,
    min,
    max,
    medianInterval: widths.length
      ? widths.length % 2
        ? widths[Math.floor(widths.length / 2)]
        : (widths[widths.length / 2 - 1] + widths[widths.length / 2]) / 2
      : null
  };
}
