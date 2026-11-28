import { describe, expect, it } from 'vitest';
import type { NetworkAadtFeature } from '../types';
import {
  NETWORK_LOW_CONFIDENCE_COLOR,
  NETWORK_OUT_OF_SCOPE_COLOR,
  geometryLines,
  geometryPoint,
  isNetworkLowConfidenceType,
  networkColor,
  networkDomain,
  networkLowConfidenceCoverage,
  networkStats
} from './geo';

const edge = (
  overrides: Partial<NetworkAadtFeature['properties']> = {},
  geometry: NetworkAadtFeature['geometry'] = {
    type: 'LineString',
    coordinates: [
      [8.5, 47.3],
      [8.6, 47.4]
    ]
  }
): NetworkAadtFeature => ({
  type: 'Feature',
  geometry,
  properties: {
    edge_id: 'E1',
    osm_type: 'primary',
    trong_pham_vi: true,
    predicted_aadt: 10000,
    q10: 8000,
    q90: 13000,
    model_version: 'f1',
    ...overrides
  }
});

describe('geometryLines', () => {
  it('đổi [lon, lat] thành [lat, lon] cho Leaflet', () => {
    expect(geometryLines({ type: 'LineString', coordinates: [[8.5, 47.3], [8.6, 47.4]] })).toEqual([
      [
        [47.3, 8.5],
        [47.4, 8.6]
      ]
    ]);
  });

  it('bỏ đoạn không đủ điểm hoặc toạ độ sai', () => {
    const lines = geometryLines({
      type: 'MultiLineString',
      coordinates: [
        [[8.5, 47.3]],
        [[8.5, null], [8.6, 47.4]] as any,
        [[8.5, 47.3], [8.6, 47.4]]
      ]
    });
    expect(lines).toHaveLength(1);
    expect(geometryLines(null)).toEqual([]);
  });

  it('lấy điểm của geometry Point', () => {
    expect(geometryPoint({ type: 'Point', coordinates: [8.5, 47.3] })).toEqual([47.3, 8.5]);
    expect(geometryPoint({ type: 'LineString', coordinates: [] })).toBeNull();
  });
});

describe('thang màu F1', () => {
  it('bỏ cạnh ngoài phạm vi khi tính dải và tô xám', () => {
    const features = [
      edge({ predicted_aadt: 1000 }),
      edge({ predicted_aadt: 100000 }),
      edge({ predicted_aadt: null, trong_pham_vi: false })
    ];
    expect(networkDomain(features)).toEqual([1000, 100000]);
    expect(networkColor(null, [1000, 100000])).toBe(NETWORK_OUT_OF_SCOPE_COLOR);
  });

  it('thang log cho màu khác nhau giữa thấp và cao', () => {
    const low = networkColor(1000, [1000, 100000]);
    const high = networkColor(100000, [1000, 100000]);
    expect(low).not.toBe(high);
    expect(networkColor(1000, [1000, 100000])).toMatch(/^rgb\(/);
  });

  it('đếm cạnh trong/ngoài phạm vi, thiếu hình học và trung vị khoảng', () => {
    const stats = networkStats([
      edge({ q10: 8000, q90: 12000 }),
      edge({ q10: 7000, q90: 10000 }),
      edge({ trong_pham_vi: false, predicted_aadt: null, q10: null, q90: null }, null)
    ]);
    expect(stats.total).toBe(3);
    expect(stats.inScope).toBe(2);
    expect(stats.outOfScope).toBe(1);
    expect(stats.lowConfidence).toBe(0);
    expect(stats.withoutGeometry).toBe(1);
    expect(stats.medianInterval).toBe(3500);
  });

  it('đánh dấu loại đường có độ phủ spatial dưới 75% (khoảng kém tin cậy)', () => {
    expect(isNetworkLowConfidenceType('service')).toBe(true);
    expect(isNetworkLowConfidenceType('trunk_link')).toBe(true);
    expect(isNetworkLowConfidenceType('primary_link')).toBe(true);
    expect(isNetworkLowConfidenceType('primary')).toBe(false);
    expect(isNetworkLowConfidenceType(null)).toBe(false);
    expect(networkLowConfidenceCoverage('service')).toBeCloseTo(60.5, 5);
    expect(networkLowConfidenceCoverage('primary')).toBeNull();
    expect(NETWORK_LOW_CONFIDENCE_COLOR).not.toBe(NETWORK_OUT_OF_SCOPE_COLOR);

    const stats = networkStats([
      edge({ osm_type: 'service' }),
      edge({ osm_type: 'primary_link' }),
      edge({ osm_type: 'primary' }),
      edge({ osm_type: 'service', trong_pham_vi: false, predicted_aadt: null, q10: null, q90: null })
    ]);
    expect(stats.inScope).toBe(3);
    expect(stats.outOfScope).toBe(1);
    // Cạnh service ngoài phạm vi đã tô xám, không tính vào nhóm kém tin cậy.
    expect(stats.lowConfidence).toBe(2);
  });
});
