import { describe, expect, it } from 'vitest';
import type { BottleneckStationFeature, BottleneckStationProperties } from '../types';
import { rankStations, stationsForMetric, vcColor, vcReason, vcSummary, vcValues } from './bottleneck';

const props = (
  overrides: Partial<BottleneckStationProperties> = {}
): BottleneckStationProperties => ({
  city: 'Vienna',
  location_id: 'A1',
  year: 2025,
  metric_type: 'AADT',
  direction: 'both',
  flow_scope: 'whole_road',
  osm_type: 'primary',
  edge_id: 'E1',
  lanes_used: 2,
  lanes_imputed: false,
  capacity_vph: 1800,
  k: 0.1,
  peak_vph: 1800,
  vc_doan: 1,
  co_den: false,
  vc_co_den: null,
  vc_rank_city: 1,
  lon: 16.37,
  lat: 48.2,
  ...overrides
});

const feature = (id: string, overrides: Partial<BottleneckStationProperties> = {}): BottleneckStationFeature => ({
  type: 'Feature',
  geometry: { type: 'Point', coordinates: [16.37, 48.2] },
  properties: props({ location_id: id, ...overrides })
});

describe('vcValues', () => {
  it('tính V/C giữa đoạn và V/C qua nút từ peak/capacity', () => {
    const vc = vcValues(props({ peak_vph: 900, capacity_vph: 1800, co_den: true }), 0.45);
    expect(vc.vcDoan).toBeCloseTo(0.5);
    expect(vc.vcCoDen).toBeCloseTo(0.5 / 0.45);
    expect(vc.vcUsed).toBeCloseTo(1.1111, 3);
    expect(vc.kind).toBe('nut');
  });

  it('g thay đổi chỉ ảnh hưởng V/C qua nút', () => {
    const p = props({ peak_vph: 900, capacity_vph: 1800, co_den: true });
    const a = vcValues(p, 0.35);
    const b = vcValues(p, 0.55);
    expect(a.vcDoan).toBeCloseTo(b.vcDoan!);
    expect(a.vcCoDen!).toBeGreaterThan(b.vcCoDen!);
    expect(vcValues(p, 0.35).vcUsed).toBeCloseTo(1.4286, 3);
    expect(vcValues(p, 0.55).vcUsed).toBeCloseTo(0.9091, 3);
  });

  it('đoạn không có đèn chỉ dùng V/C giữa đoạn', () => {
    const vc = vcValues(props({ peak_vph: 2000, capacity_vph: 1000, co_den: false }), 0.45);
    expect(vc.vcUsed).toBeCloseTo(2);
    expect(vc.vcCoDen).toBeNull();
    expect(vc.kind).toBe('doan');
  });

  it('lùi về cột artifact khi thiếu peak/capacity', () => {
    const vc = vcValues(props({ peak_vph: null, capacity_vph: null, vc_doan: 0.8, co_den: true, vc_co_den: 1.0 }), 0.45);
    expect(vc.vcDoan).toBeCloseTo(0.8);
    expect(vc.vcCoDen).toBeCloseTo(1.0);
    const atG05 = vcValues(props({ peak_vph: null, capacity_vph: null, vc_doan: 0.8, co_den: true, vc_co_den: 1.0 }), 0.5);
    expect(atG05.vcCoDen).toBeCloseTo(0.9);
  });

  it('thiếu cả hai thì V/C dùng là null', () => {
    const vc = vcValues(props({ peak_vph: null, capacity_vph: null, vc_doan: null, co_den: false }), 0.45);
    expect(vc.vcUsed).toBeNull();
    expect(vc.kind).toBe('none');
  });
});

describe('rankStations', () => {
  const rows = [
    feature('A', { peak_vph: 900, capacity_vph: 1800, co_den: false }),
    feature('B', { peak_vph: 1800, capacity_vph: 1800, co_den: false }),
    feature('C', { peak_vph: 900, capacity_vph: 1800, co_den: true })
  ];

  it('xếp theo V/C dùng, tăng khi g giảm', () => {
    const at045 = rankStations(rows, 0.45);
    expect(at045.map((r) => r.feature.properties.location_id)).toEqual(['C', 'B', 'A']);
    const at055 = rankStations(rows, 0.55);
    expect(at055.map((r) => r.feature.properties.location_id)).toEqual(['B', 'C', 'A']);
  });

  it('giới hạn số dòng và đánh số từ 1', () => {
    const top2 = rankStations(rows, 0.45, 2);
    expect(top2).toHaveLength(2);
    expect(top2[0].rank).toBe(1);
    expect(top2[1].rank).toBe(2);
  });
});

describe('stationsForMetric', () => {
  const rows = [
    feature('A', { metric_type: 'AADT' }),
    feature('A', { metric_type: 'AAWT' }),
    feature('B', { metric_type: 'AADT' }),
    feature('B', { metric_type: 'AAWT' })
  ];

  it('giữ một dòng mỗi trạm theo chỉ số đang chọn', () => {
    const res = stationsForMetric(rows, 'AAWT');
    expect(res.metric).toBe('AAWT');
    expect(res.features.map((f) => f.properties.location_id)).toEqual(['A', 'B']);
  });

  it('chỉ số không có trong F8 thì dùng AADT', () => {
    const res = stationsForMetric(rows, 'TR_AADT');
    expect(res.metric).toBe('AADT');
    expect(res.features).toHaveLength(2);
  });

  it('không có trạm thì trả rỗng', () => {
    expect(stationsForMetric([], 'AADT')).toEqual({ metric: null, features: [] });
  });
});

describe('vcReason', () => {
  it('nêu lý do vượt khả năng ở nút có đèn', () => {
    const p = props({ peak_vph: 1800, capacity_vph: 1800, co_den: true });
    const reason = vcReason(p, vcValues(p, 0.45));
    expect(reason).toContain('nút có đèn vượt khả năng');
  });

  it('nêu lý do giữa đoạn và số làn suy', () => {
    const p = props({ peak_vph: 500, capacity_vph: 1800, co_den: false, lanes_imputed: true });
    const reason = vcReason(p, vcValues(p, 0.45));
    expect(reason).toContain('giữa đoạn còn dư');
    expect(reason).toContain('số làn suy theo loại đường');
  });

  it('làm tròn 2 chữ số trước khi so ngưỡng để lý do khớp cột hiển thị', () => {
    const p = props({ peak_vph: 1799.9, capacity_vph: 1800, co_den: false });
    const vc = vcValues(p, 0.45);
    expect(vc.vcUsed).toBeGreaterThan(0.9999);
    expect(vcReason(p, vc)).toContain('vượt khả năng');
    expect(vcColor(vc.vcUsed)).toBe('#dc2626');
  });

  it('ghi rõ flow_scope unknown', () => {
    const p = props({ flow_scope: 'unknown' });
    expect(vcReason(p, vcValues(p, 0.45))).toContain('flow_scope unknown');
  });
});

describe('vcSummary và vcColor', () => {
  it('đếm trạm vượt và sát giới hạn', () => {
    const rows = [
      feature('A', { peak_vph: 2000, capacity_vph: 1800 }),
      feature('B', { peak_vph: 1700, capacity_vph: 1800 }),
      feature('C', { peak_vph: 500, capacity_vph: 1800 })
    ];
    const s = vcSummary(rows, 0.45);
    expect(s.total).toBe(3);
    expect(s.overOne).toBe(1);
    expect(s.nearLimit).toBe(1);
    expect(s.maxVc).toBeCloseTo(2000 / 1800);
  });

  it('màu theo ngưỡng V/C', () => {
    expect(vcColor(1.2)).toBe('#dc2626');
    expect(vcColor(0.95)).toBe('#ea580c');
    expect(vcColor(0.75)).toBe('#d97706');
    expect(vcColor(0.55)).toBe('#65a30d');
    expect(vcColor(0.2)).toBe('#16a34a');
    expect(vcColor(null)).toBe('#94a3b8');
  });
});
