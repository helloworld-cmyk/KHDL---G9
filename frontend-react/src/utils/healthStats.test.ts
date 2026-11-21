import { describe, expect, it } from 'vitest';
import type { TrafficRow } from '../types';
import { MAD_SCALE_FLOOR, MAD_TO_SIGMA, computeHealth, median } from './healthStats';

const row = (overrides: Partial<TrafficRow> = {}): TrafficRow => ({
  city: 'London',
  year: 2024,
  location_id: 'a',
  direction: 'both',
  metric_type: 'AADT',
  value: 1000,
  data_kind: 'observed',
  flow_scope: 'whole_road',
  osm_type: 'primary',
  osm_lanes: 2,
  osm_maxspeed: 50,
  osm_match_status: 'matched',
  ml_label_ok: true,
  quality_flags: [],
  lon: 0,
  lat: 0,
  ...overrides
});

const FACTORS = [
  0.62, 0.71, 0.78, 0.85, 0.91, 0.95, 0.98, 1.0, 1.0, 1.02, 1.05, 1.09, 1.14, 1.2, 1.28, 1.38,
  1.5, 1.7, 2.1, 3.0, 0.45
];

const twoYears = () => {
  const previous: TrafficRow[] = [];
  const current: TrafficRow[] = [];
  FACTORS.forEach((factor, index) => {
    previous.push(row({ location_id: `s${index}`, value: 1000 }));
    current.push(row({ location_id: `s${index}`, value: Math.round(1000 * factor) }));
  });
  return { previous, current };
};

describe('computeHealth', () => {
  it('gắn cờ đúng trạm thay đổi lớn khi các trạm còn lại đứng yên', () => {
    const current = Array.from({ length: 8 }, (_, index) =>
      row({ location_id: `s${index}`, value: 1000 })
    );
    const previous = current.map((item) => ({ ...item }));
    current.push(row({ location_id: 'big', value: 1800 }));
    previous.push(row({ location_id: 'big', value: 1000 }));

    const result = computeHealth(current, previous, 3.5);

    expect(result.rows).toHaveLength(9);
    expect(result.flagged).toBe(1);
    expect(result.rows.find((item) => item.location_id === 'big')?.flagged).toBe(true);
  });

  it('dùng hệ số 1,4826 × MAD thay vì 0,6745 × MAD', () => {
    const { previous, current } = twoYears();
    const result = computeHealth(current, previous, 3.5);
    const deltas = result.rows.map((item) => item.deltaLog);
    const center = median(deltas);
    const mad = median(deltas.map((delta) => Math.abs(delta - center)));

    // MAD của fixture lớn hơn sàn, nên scale phải đúng bằng 1,4826 × MAD.
    expect(mad).toBeGreaterThan(MAD_SCALE_FLOOR);
    expect(result.scale).toBeCloseTo(MAD_TO_SIGMA * mad, 12);

    // Hệ số cũ làm z lớn hơn 1,4826 / 0,6745 ≈ 2,198 lần.
    const probe = result.rows[result.rows.length - 1];
    const oldScale = Math.max(0.6745 * mad, MAD_SCALE_FLOOR);
    const oldZ = (probe.deltaLog - center) / oldScale;
    expect(oldZ / probe.z).toBeCloseTo(MAD_TO_SIGMA / 0.6745, 3);
  });

  it('tính z = (Δlog − trung vị) / scale cho mọi trạm', () => {
    const { previous, current } = twoYears();
    const result = computeHealth(current, previous, 3.5);
    const center = result.medianDelta;

    for (const item of result.rows) {
      expect(item.z).toBeCloseTo((item.deltaLog - center) / result.scale, 12);
      expect(item.flagged).toBe(Math.abs(item.z) >= 3.5);
      expect(item.signal).toBe(item.flagged ? (item.z > 0 ? 'Tăng' : 'Giảm') : '—');
    }
    expect(result.flagged).toBe(result.rows.filter((item) => item.flagged).length);
  });

  it('trả rỗng khi hai năm không có trạm chung', () => {
    const current = [row({ location_id: 'a' })];
    const previous = [row({ location_id: 'b' })];
    const result = computeHealth(current, previous, 3.5);

    expect(result.rows).toHaveLength(0);
    expect(result.flagged).toBe(0);
  });

  it('bỏ qua giá trị AADT ≤ 0 hoặc không hữu hạn', () => {
    const current = [row({ location_id: 'a', value: 1000 }), row({ location_id: 'b', value: 0 })];
    const previous = [row({ location_id: 'a', value: 900 }), row({ location_id: 'b', value: 900 })];
    const result = computeHealth(current, previous, 3.5);

    expect(result.rows.map((item) => item.location_id)).toEqual(['a']);
  });
});
