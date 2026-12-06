import type { BottleneckStationFeature, BottleneckStationProperties } from '../types';

/** Tham số mặc định của F8 (7.3): K trong khoảng 8–12%, L/C = 0,1, hai pha → g = 0,45. */
export const K_DEFAULT = 0.1;
export const K_MIN = 0.06;
export const K_MAX = 0.16;
export const G_DEFAULT = 0.45;
export const G_MIN = 0.35;
export const G_MAX = 0.55;
export const TOP_BOTTLENECKS = 20;

/** g của artifact F8 (outputs/bottleneck/README.md): vc_co_den = peak / (0,45 × capacity). */
export const G_ARTIFACT = 0.45;

export interface VcValues {
  vcDoan: number | null;
  vcCoDen: number | null;
  /** V/C dùng để xếp hạng: V/C qua nút có đèn nếu có, ngược lại V/C giữa đoạn. */
  vcUsed: number | null;
  kind: 'nut' | 'doan' | 'none';
}

/**
 * Tính V/C hiển thị từ peak_vph và capacity_vph, để thanh trượt g đổi đúng
 * vc_co_den = peak / (g × capacity). Không có hai cột đó thì lùi về V/C của artifact
 * và coi g gốc = 0,45.
 */
export function vcValues(p: BottleneckStationProperties, g: number): VcValues {
  const capacity = p.capacity_vph != null && p.capacity_vph > 0 ? Number(p.capacity_vph) : null;
  const peak = p.peak_vph != null && p.peak_vph >= 0 ? Number(p.peak_vph) : null;
  const gSafe = g > 0 ? g : G_ARTIFACT;

  let vcDoan = capacity !== null && peak !== null ? peak / capacity : null;
  if (vcDoan === null && p.vc_doan != null) vcDoan = Number(p.vc_doan);

  let vcCoDen: number | null = null;
  if (p.co_den) {
    if (capacity !== null && peak !== null) {
      vcCoDen = peak / (gSafe * capacity);
    } else if (p.vc_co_den != null) {
      vcCoDen = Number(p.vc_co_den) * (G_ARTIFACT / gSafe);
    }
  }

  const vcUsed = vcCoDen ?? vcDoan;
  return {
    vcDoan,
    vcCoDen,
    vcUsed,
    kind: vcCoDen !== null ? 'nut' : vcDoan !== null ? 'doan' : 'none'
  };
}

/** Lý do ngắn gọn vì sao trạm nằm trong danh sách điểm nghẽn (7.3 M1). */
export function vcReason(p: BottleneckStationProperties, vc: VcValues): string {
  const parts: string[] = [];
  // So ngưỡng trên giá trị đã làm tròn 2 chữ số để lý do khớp cột V/C hiển thị.
  const shown = vc.vcUsed === null ? null : Math.round(vc.vcUsed * 100) / 100;

  if (p.flow_scope === 'unknown') {
    parts.push('flow_scope unknown: không đối chiếu hướng');
  }
  if (shown === null) {
    parts.push('thiếu số làn/khả năng nên không tính V/C');
  } else if (vc.kind === 'nut') {
    parts.push(shown >= 1 ? 'nút có đèn vượt khả năng' : shown >= 0.9 ? 'nút có đèn sát giới hạn' : 'nút có đèn còn dư');
  } else {
    parts.push(shown >= 1 ? 'giữa đoạn vượt khả năng' : shown >= 0.9 ? 'giữa đoạn sát giới hạn' : 'giữa đoạn còn dư');
  }
  if (p.lanes_imputed) parts.push('số làn suy theo loại đường');
  if (!p.edge_id) parts.push('chưa ghép được cạnh mạng đường');

  return parts.join(' · ');
}

export interface RankedStation {
  feature: BottleneckStationFeature;
  rank: number;
  vc: VcValues;
  reason: string;
}

/**
 * Một trạm có một dòng cho mỗi chỉ số (AADT, AAWT); giữ đúng một chỉ số để không đếm trùng trạm.
 * Chỉ số đang chọn không có trong F8 thì dùng AADT, rồi tới chỉ số đầu tiên có mặt.
 */
export function stationsForMetric(
  features: BottleneckStationFeature[],
  metric: string | null | undefined
): { metric: string | null; features: BottleneckStationFeature[] } {
  const available = new Set(features.map((f) => f.properties.metric_type));
  const chosen =
    metric && available.has(metric)
      ? metric
      : available.has('AADT')
        ? 'AADT'
        : (features[0]?.properties.metric_type ?? null);
  return {
    metric: chosen,
    features: features.filter((f) => f.properties.metric_type === chosen)
  };
}

/** Xếp hạng theo V/C dùng (g có thể đổi thứ hạng), lấy `limit` dòng đầu. */
export function rankStations(
  features: BottleneckStationFeature[],
  g: number,
  limit = TOP_BOTTLENECKS
): RankedStation[] {
  const rows: Omit<RankedStation, 'rank'>[] = features.map((feature) => {
    const vc = vcValues(feature.properties, g);
    return { feature, vc, reason: vcReason(feature.properties, vc) };
  });

  rows.sort((a, b) => {
    const va = a.vc.vcUsed ?? -Infinity;
    const vb = b.vc.vcUsed ?? -Infinity;
    if (vb !== va) return vb - va;
    return a.feature.properties.location_id.localeCompare(b.feature.properties.location_id);
  });

  return rows.slice(0, limit).map((row, i) => ({ ...row, rank: i + 1 }));
}

/** Số liệu tóm tắt cho dải KPI của màn hình F8. */
export function vcSummary(
  features: BottleneckStationFeature[],
  g: number
): { total: number; overOne: number; nearLimit: number; signalised: number; maxVc: number | null; medianVc: number | null } {
  let overOne = 0;
  let nearLimit = 0;
  let signalised = 0;
  const values: number[] = [];

  for (const f of features) {
    const vc = vcValues(f.properties, g);
    if (f.properties.co_den) signalised += 1;
    if (vc.vcUsed === null) continue;
    values.push(vc.vcUsed);
    const shown = Math.round(vc.vcUsed * 100) / 100;
    if (shown >= 1) overOne += 1;
    else if (shown >= 0.9) nearLimit += 1;
  }
  values.sort((a, b) => a - b);

  return {
    total: features.length,
    overOne,
    nearLimit,
    signalised,
    maxVc: values.length ? values[values.length - 1] : null,
    medianVc: values.length ? values[Math.floor(values.length / 2)] : null
  };
}

/** Màu trạm theo V/C: xanh (còn dư) → cam (sát giới hạn) → đỏ (vượt khả năng). */
export function vcColor(vc: number | null | undefined): string {
  if (vc === null || vc === undefined || !Number.isFinite(vc)) return '#94a3b8';
  const shown = Math.round(vc * 100) / 100;
  if (shown >= 1) return '#dc2626';
  if (shown >= 0.9) return '#ea580c';
  if (shown >= 0.7) return '#d97706';
  if (shown >= 0.5) return '#65a30d';
  return '#16a34a';
}

export const VC_BUCKETS = [
  { label: '< 0,5', color: '#16a34a' },
  { label: '0,5–0,7', color: '#65a30d' },
  { label: '0,7–0,9', color: '#d97706' },
  { label: '0,9–1,0', color: '#ea580c' },
  { label: '≥ 1,0', color: '#dc2626' }
];
