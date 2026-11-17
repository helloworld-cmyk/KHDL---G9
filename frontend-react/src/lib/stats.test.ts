import { describe, expect, it } from 'vitest'
import type { City, TrafficRow } from './types'
import {
  commonYears,
  computeHealth,
  computeStats,
  distributionProfile,
  histogram,
  roadComparison,
} from './stats'

const row = (overrides: Partial<TrafficRow> = {}): TrafficRow => ({
  city: 'London',
  year: 2025,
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
  ...overrides,
})

const city = (name: string, years: number[], metrics = ['AADT']): City => ({
  city: name,
  country: 'x',
  year_min: Math.min(...years),
  year_max: Math.max(...years),
  years,
  n_locations: 1,
  metric_types: metrics,
  data_kinds: ['observed'],
  ml_label_ok_rate: 1,
  center: [0, 0],
})

describe('computeStats', () => {
  it('computes median and mean on valid values only', () => {
    const stats = computeStats([row({ value: 100 }), row({ value: 300 }), row({ value: 0 })])
    expect(stats.n).toBe(2)
    expect(stats.median).toBe(200)
    expect(stats.mean).toBe(200)
  })
})

describe('commonYears', () => {
  it('returns shared years, newest first', () => {
    expect(commonYears(city('a', [2020, 2021, 2022]), city('b', [2021, 2022, 2023]))).toEqual([2022, 2021])
  })
})

describe('computeHealth', () => {
  it('flags only the large year-over-year move', () => {
    const current = Array.from({ length: 8 }, (_, index) => row({ location_id: `s${index}` }))
    const previous = current.map((item) => ({ ...item }))
    current.push(row({ location_id: 'big', value: 1800 }))
    previous.push(row({ location_id: 'big', value: 1000 }))

    const result = computeHealth(current, previous, 3.5)

    expect(result.rows).toHaveLength(9)
    expect(result.flagged).toBe(1)
    expect(result.rows.find((item) => item.location_id === 'big')?.flagged).toBe(true)
  })
})

describe('histogram', () => {
  it('keeps the total count', () => {
    const bins = histogram([row({ value: 100 }), row({ value: 1000 }), row({ value: 10000 })], 10)
    expect(bins.reduce((total, bin) => total + bin.count, 0)).toBe(3)
  })
})

describe('distributionProfile', () => {
  it('returns one percentage series per city', () => {
    const profile = distributionProfile(
      [row({ value: 100 }), row({ value: 1000 })],
      [row({ value: 500 }), row({ value: 5000 })],
      8,
    )
    expect(profile).toHaveLength(8)
    expect(profile.some((point) => point.a > 0)).toBe(true)
    expect(profile.some((point) => point.b > 0)).toBe(true)
  })
})

describe('roadComparison', () => {
  it('compares road types with at least five points in both cities', () => {
    const rowsA = Array.from({ length: 5 }, (_, index) => row({ location_id: `a${index}`, value: 1000, osm_type: 'primary' }))
    const rowsB = Array.from({ length: 5 }, (_, index) => row({ location_id: `b${index}`, value: 500, osm_type: 'primary' }))
    const result = roadComparison(rowsA, rowsB)
    expect(result).toHaveLength(1)
    expect(result[0].medianA).toBe(1000)
    expect(result[0].medianB).toBe(500)
    expect(result[0].delta).toBeCloseTo(-50)
  })
})
