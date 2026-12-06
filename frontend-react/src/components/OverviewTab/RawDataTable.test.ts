import { describe, expect, it } from 'vitest';
import type { TrafficRow } from '../../types';
import { searchRows } from './RawDataTable';

const row = (id: string, osm: string | null): TrafficRow => ({
  city: 'London',
  year: 2025,
  location_id: id,
  metric_type: 'AADT',
  value: 1000,
  data_kind: 'observed',
  flow_scope: 'whole_road',
  osm_type: osm,
  ml_label_ok: true,
  lon: -0.1,
  lat: 51.5
});

describe('searchRows', () => {
  it('does not crash on stations without an OSM match and still finds them by id', () => {
    const rows = [row('16012', null), row('A1', 'primary')];
    expect(searchRows(rows, 'prim').map((r) => r.location_id)).toEqual(['A1']);
    expect(searchRows(rows, '1601').map((r) => r.location_id)).toEqual(['16012']);
  });

  it('returns every row for an empty term', () => {
    const rows = [row('A1', null)];
    expect(searchRows(rows, '  ')).toBe(rows);
  });
});
