import { describe, expect, it } from 'vitest';
import { flattenTemporal } from './apiClient';

const series = (metric: string, extra: Record<string, unknown> = {}) => ({
  city: 'London',
  metric_type: metric,
  location_id: null,
  direction: null,
  trend: 'decreasing',
  theil_sen_slope: -290.6,
  quality_flags: null,
  points: [
    { year: 2016, value: 72907, base_year_index: 98.8, n_locations: 36 },
    { year: 2015, value: 74974, base_year_index: 97.4, n_locations: 69 }
  ],
  ...extra
});

describe('flattenTemporal', () => {
  it('turns the series of /stats/temporal into one row per year', () => {
    const rows = flattenTemporal([series('AAWT'), series('AADT')], 'AADT');
    expect(rows.map((r) => r.year)).toEqual([2015, 2016]);
    expect(rows[0]).toMatchObject({ metric_type: 'AADT', median_value: 74974, base_year_index: 97.4, n_locations: 69 });
  });

  it('prefers the city-level whole_road series', () => {
    const station = series('AADT', { location_id: 'S1', flow_scope: 'whole_road' });
    const oneDir = series('AADT', { flow_scope: 'one_direction', points: [{ year: 2020, value: 1 }] });
    const whole = series('AADT', { flow_scope: 'whole_road', points: [{ year: 2020, value: 2 }] });
    expect(flattenTemporal([station, oneDir, whole], 'AADT')[0].median_value).toBe(2);
  });

  it('keeps rows that are already flat (mock data)', () => {
    const flat = [{ city: 'X', metric_type: 'AADT', year: 2020, median_value: 5 }];
    expect(flattenTemporal(flat, 'AADT')).toBe(flat);
  });
});
