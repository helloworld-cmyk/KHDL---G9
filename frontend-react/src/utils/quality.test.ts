import { describe, expect, it } from 'vitest';
import type { QualityStationFeature, QualityStationProperties } from '../types';
import { qualityCounts, sortForReview, splitSignals } from './quality';

const feature = (
  id: string,
  overrides: Partial<QualityStationProperties> = {}
): QualityStationFeature => ({
  type: 'Feature',
  geometry: null,
  properties: {
    city: 'Zurich',
    location_id: id,
    year: 2025,
    metric_type: 'AADT',
    osm_type: 'primary',
    signals: [],
    signals_checked: ['thieu_do_phu', 'lech_nam_truoc'],
    months_covered: 12,
    coverage_ratio: 1,
    yoy_log_change: 0,
    city_median_log_change: 0,
    yoy_robust_z: 0,
    muc_tin_cay: 'tin_cay',
    can_kiem_tra: false,
    ly_do: null,
    lon: 8.5,
    lat: 47.4,
    ...overrides
  }
});

describe('qualityCounts', () => {
  it('đếm theo mức tin cậy và số trạm cần kiểm tra', () => {
    const res = qualityCounts([
      feature('A'),
      feature('B', { muc_tin_cay: 'khong_nen_dung', can_kiem_tra: true }),
      feature('C', { muc_tin_cay: 'chua_du_thong_tin' })
    ]);
    expect(res.total).toBe(3);
    expect(res.byLevel.tin_cay).toBe(1);
    expect(res.byLevel.khong_nen_dung).toBe(1);
    expect(res.byLevel.chua_du_thong_tin).toBe(1);
    expect(res.canKiemTra).toBe(1);
  });
});

describe('sortForReview', () => {
  it('trạm cần kiểm tra trước, rồi mức nặng hơn, rồi |z| lớn hơn', () => {
    const rows = [
      feature('A', { yoy_robust_z: 1 }),
      feature('B', { muc_tin_cay: 'dung_duoc_co_ghi_chu', yoy_robust_z: -5 }),
      feature('C', { muc_tin_cay: 'dung_duoc_co_ghi_chu', yoy_robust_z: 4 }),
      feature('D', { can_kiem_tra: true }),
      feature('E', { muc_tin_cay: 'khong_nen_dung' })
    ];
    expect(sortForReview(rows).map((f) => f.properties.location_id)).toEqual([
      'D',
      'E',
      'B',
      'C',
      'A'
    ]);
  });
});

describe('splitSignals', () => {
  it('tách chuỗi nối bằng dấu chấm phẩy của city_review.csv', () => {
    expect(splitSignals('khong_do_truc_tiep;nhieu_vi_tri; ')).toEqual([
      'khong_do_truc_tiep',
      'nhieu_vi_tri'
    ]);
    expect(splitSignals(null)).toEqual([]);
  });
});
