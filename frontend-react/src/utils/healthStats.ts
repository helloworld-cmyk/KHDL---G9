import type { TrafficRow } from '../types';

/**
 * Hệ số nhất quán MAD → độ lệch chuẩn của phân phối chuẩn: sigma ≈ 1,4826 × MAD.
 *
 * Điểm z của tab "Sức khỏe trạm":
 *   Δlog     = log(1 + AADT năm nay) − log(1 + AADT năm trước)
 *   z        = (Δlog − trung vị Δlog) / (1,4826 × MAD)
 *   MAD      = trung vị của |Δlog − trung vị Δlog|
 *
 * (Bản ở nhánh `lam` dùng 0,6745 × MAD, tức z lớn hơn khoảng 2,2 lần — đã sửa theo kế hoạch 7.1.)
 */
export const MAD_TO_SIGMA = 1.4826;

/**
 * Sàn của mẫu số. Khi phần lớn Δlog = 0 (ví dụ dữ liệu carried_forward), MAD = 0
 * và z sẽ bùng nổ thành ±∞ nếu chia thẳng. Sàn 0,03 giữ điểm z hữu hạn.
 */
export const MAD_SCALE_FLOOR = 0.03;

export function median(values: number[]): number {
  if (values.length === 0) return Number.NaN;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export interface HealthRow extends TrafficRow {
  prevValue: number;
  deltaLog: number;
  pctChange: number;
  z: number;
  flagged: boolean;
  signal: 'Tăng' | 'Giảm' | '—';
}

interface HealthBaseRow extends TrafficRow {
  prevValue: number;
  deltaLog: number;
  pctChange: number;
}

export interface HealthComputed {
  rows: HealthRow[];
  medianDelta: number;
  medianPct: number;
  scale: number;
  flagged: number;
}

const healthKey = (row: TrafficRow): string =>
  `${row.location_id}|${row.direction ?? ''}|${row.metric_type}`;

const isValidValue = (row: TrafficRow): boolean =>
  Number.isFinite(row.value) && row.value > 0;

/**
 * Ghép từng trạm giữa hai năm (cùng location_id + direction + metric_type),
 * so mức thay đổi của trạm với mức thay đổi điển hình của cả thành phố.
 */
export function computeHealth(
  current: TrafficRow[],
  previous: TrafficRow[],
  threshold: number
): HealthComputed {
  const prevMap = new Map<string, TrafficRow>();
  for (const row of previous) {
    if (isValidValue(row)) prevMap.set(healthKey(row), row);
  }

  const base: HealthBaseRow[] = [];
  for (const row of current) {
    if (!isValidValue(row)) continue;
    const prev = prevMap.get(healthKey(row));
    if (!prev || !(prev.value > 0)) continue;
    // log1p giữ phép biến đổi hữu hạn khi AADT nhỏ; hiệu hai log chính là log tỷ lệ.
    const deltaLog = Math.log1p(row.value) - Math.log1p(prev.value);
    base.push({
      ...row,
      prevValue: prev.value,
      deltaLog,
      pctChange: Math.expm1(deltaLog) * 100
    });
  }

  if (base.length === 0) {
    return {
      rows: [],
      medianDelta: Number.NaN,
      medianPct: Number.NaN,
      scale: Number.NaN,
      flagged: 0
    };
  }

  const deltas = base.map((row) => row.deltaLog);
  const medianDelta = median(deltas);
  const mad = median(deltas.map((delta) => Math.abs(delta - medianDelta)));
  // Công thức 7.1: z = (Δlog − median) / (1,4826 × MAD), có sàn chống chia cho 0.
  const scale = Math.max(MAD_TO_SIGMA * mad, MAD_SCALE_FLOOR);

  const rows: HealthRow[] = base.map((row) => {
    const z = (row.deltaLog - medianDelta) / scale;
    const flagged = Math.abs(z) >= threshold;
    const signal: HealthRow['signal'] = flagged ? (z > 0 ? 'Tăng' : 'Giảm') : '—';
    return { ...row, z, flagged, signal };
  });

  return {
    rows,
    medianDelta,
    medianPct: Math.expm1(medianDelta) * 100,
    scale,
    flagged: rows.filter((row) => row.flagged).length
  };
}
