import { clamp, fmtCompact, median, quantile } from './format'
import { osmTypeLabel } from './labels'
import type { City, TrafficRow } from './types'

export interface Stats {
  n: number
  median: number
  mean: number
  p10: number
  p90: number
  osm: number
  clean: number
  lanesMissing: number
  speedMissing: number
  estimated: number
}

export const validRows = (rows: TrafficRow[]): TrafficRow[] =>
  rows.filter((row) => Number.isFinite(row.value) && row.value > 0)

const share = (values: boolean[]): number =>
  values.length ? values.filter(Boolean).length / values.length : Number.NaN

export function computeStats(rows: TrafficRow[]): Stats {
  const valid = validRows(rows)
  const values = valid.map((row) => row.value)
  return {
    n: valid.length,
    median: median(values),
    mean: values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : Number.NaN,
    p10: quantile(values, 0.1),
    p90: quantile(values, 0.9),
    osm: share(valid.map((row) => row.osm_match_status === 'matched')),
    clean: share(valid.map((row) => row.ml_label_ok)),
    lanesMissing: share(valid.map((row) => row.osm_lanes === null)),
    speedMissing: share(valid.map((row) => row.osm_maxspeed === null)),
    estimated: share(valid.map((row) => row.data_kind !== 'observed')),
  }
}

export interface HistBin {
  x: number
  label: string
  count: number
  pct: number
}

export function histogram(rows: TrafficRow[], bins = 30): HistBin[] {
  const values = validRows(rows).map((row) => row.value)
  if (!values.length) return []
  const logs = values.map((value) => Math.log10(value))
  const lo = Math.floor(Math.min(...logs))
  const hi = Math.ceil(Math.max(...logs))
  const span = Math.max(hi - lo, 1)
  const step = span / bins
  const counts = new Array<number>(bins).fill(0)
  for (const value of logs) {
    const idx = clamp(Math.floor((value - lo) / step), 0, bins - 1)
    counts[idx] += 1
  }
  return counts.map((count, index) => {
    const center = lo + (index + 0.5) * step
    return {
      x: center,
      label: fmtCompact(10 ** center),
      count,
      pct: (count / values.length) * 100,
    }
  })
}

export interface RoadRange {
  type: string
  label: string
  n: number
  p10: number
  median: number
  p90: number
}

export function roadRanges(rows: TrafficRow[], max = 6): RoadRange[] {
  const groups = new Map<string, number[]>()
  for (const row of validRows(rows)) {
    if (!row.osm_type) continue
    const list = groups.get(row.osm_type) ?? []
    list.push(row.value)
    groups.set(row.osm_type, list)
  }
  return [...groups.entries()]
    .filter(([, values]) => values.length >= 3)
    .map(([type, values]) => ({
      type,
      label: osmTypeLabel(type),
      n: values.length,
      p10: quantile(values, 0.1),
      median: median(values),
      p90: quantile(values, 0.9),
    }))
    .sort((a, b) => b.n - a.n)
    .slice(0, max)
}

export function countBy(
  rows: TrafficRow[],
  key: 'data_kind' | 'flow_scope',
): Array<{ key: string; count: number }> {
  const counts = new Map<string, number>()
  for (const row of rows) {
    const value = row[key]
    counts.set(value, (counts.get(value) ?? 0) + 1)
  }
  return [...counts.entries()]
    .map(([value, count]) => ({ key: value, count }))
    .sort((a, b) => b.count - a.count)
}

export function flagCounts(rows: TrafficRow[]): Array<{ flag: string; count: number }> {
  const counts = new Map<string, number>()
  for (const row of rows) {
    for (const flag of row.quality_flags) {
      counts.set(flag, (counts.get(flag) ?? 0) + 1)
    }
  }
  return [...counts.entries()]
    .map(([flag, count]) => ({ flag, count }))
    .sort((a, b) => b.count - a.count)
}

export interface HealthRow extends TrafficRow {
  prevValue: number
  deltaLog: number
  pctChange: number
  z: number
  flagged: boolean
  signal: 'Tăng' | 'Giảm' | '—'
}

export interface HealthComputed {
  rows: HealthRow[]
  medianDelta: number
  medianPct: number
  scale: number
  flagged: number
}

const keyOf = (row: TrafficRow): string =>
  `${row.location_id}|${row.direction}|${row.metric_type}`

export function computeHealth(
  current: TrafficRow[],
  previous: TrafficRow[],
  threshold: number,
): HealthComputed {
  const prevMap = new Map<string, TrafficRow>()
  for (const row of validRows(previous)) prevMap.set(keyOf(row), row)

  const base: Array<Omit<HealthRow, 'z' | 'flagged' | 'signal'>> = []
  for (const row of validRows(current)) {
    const prev = prevMap.get(keyOf(row))
    if (!prev || !(prev.value > 0)) continue
    const deltaLog = Math.log1p(row.value) - Math.log1p(prev.value)
    base.push({
      ...row,
      prevValue: prev.value,
      deltaLog,
      pctChange: (Math.expm1(deltaLog)) * 100,
    })
  }
  if (!base.length) {
    return { rows: [], medianDelta: Number.NaN, medianPct: Number.NaN, scale: Number.NaN, flagged: 0 }
  }
  const deltas = base.map((row) => row.deltaLog)
  const medianDelta = median(deltas)
  const mad = median(deltas.map((delta) => Math.abs(delta - medianDelta)))
  const scale = Math.max(0.6745 * mad, 0.03)
  const rows: HealthRow[] = base.map((row) => {
    const z = (row.deltaLog - medianDelta) / scale
    const flagged = Math.abs(z) >= threshold
    const signal: HealthRow['signal'] = flagged ? (z > 0 ? 'Tăng' : 'Giảm') : '—'
    return { ...row, z, flagged, signal }
  })
  return {
    rows,
    medianDelta,
    medianPct: Math.expm1(medianDelta) * 100,
    scale,
    flagged: rows.filter((row) => row.flagged).length,
  }
}

export function commonYears(a: City | undefined, b: City | undefined): number[] {
  if (!a || !b) return []
  const yearsB = new Set(b.years ?? [])
  return (a.years ?? []).filter((year) => yearsB.has(year)).sort((x, y) => y - x)
}

export function commonMetrics(a: City | undefined, b: City | undefined): string[] {
  if (!a || !b) return []
  const metricsB = new Set(b.metric_types ?? [])
  return (a.metric_types ?? []).filter((metric) => metricsB.has(metric))
}

export interface ProfilePoint {
  x: number
  label: string
  a: number
  b: number
}

export function distributionProfile(
  rowsA: TrafficRow[],
  rowsB: TrafficRow[],
  bins = 24,
): ProfilePoint[] {
  const valuesA = validRows(rowsA).map((row) => Math.log10(row.value))
  const valuesB = validRows(rowsB).map((row) => Math.log10(row.value))
  const all = [...valuesA, ...valuesB]
  if (!all.length) return []
  const lo = Math.floor(Math.min(...all))
  const hi = Math.ceil(Math.max(...all))
  const span = Math.max(hi - lo, 1)
  const step = span / bins
  const binsA = new Array<number>(bins).fill(0)
  const binsB = new Array<number>(bins).fill(0)
  for (const value of valuesA) {
    binsA[clamp(Math.floor((value - lo) / step), 0, bins - 1)] += 1
  }
  for (const value of valuesB) {
    binsB[clamp(Math.floor((value - lo) / step), 0, bins - 1)] += 1
  }
  return binsA.map((countA, index) => {
    const center = lo + (index + 0.5) * step
    return {
      x: center,
      label: fmtCompact(10 ** center),
      a: valuesA.length ? (countA / valuesA.length) * 100 : 0,
      b: valuesB.length ? (binsB[index] / valuesB.length) * 100 : 0,
    }
  })
}

export interface RoadComparison {
  road: string
  label: string
  nA: number
  nB: number
  medianA: number
  medianB: number
  delta: number
}

export function roadComparison(
  rowsA: TrafficRow[],
  rowsB: TrafficRow[],
  max = 6,
): RoadComparison[] {
  const groupsA = new Map<string, number[]>()
  const groupsB = new Map<string, number[]>()
  for (const row of validRows(rowsA)) {
    if (!row.osm_type) continue
    groupsA.set(row.osm_type, [...(groupsA.get(row.osm_type) ?? []), row.value])
  }
  for (const row of validRows(rowsB)) {
    if (!row.osm_type) continue
    groupsB.set(row.osm_type, [...(groupsB.get(row.osm_type) ?? []), row.value])
  }
  return [...groupsA.entries()]
    .filter(([road, values]) => (groupsB.get(road)?.length ?? 0) >= 5 && values.length >= 5)
    .map(([road, valuesA]) => {
      const valuesB = groupsB.get(road) ?? []
      const medianA = median(valuesA)
      const medianB = median(valuesB)
      return {
        road,
        label: osmTypeLabel(road),
        nA: valuesA.length,
        nB: valuesB.length,
        medianA,
        medianB,
        delta: medianA > 0 ? (medianB / medianA - 1) * 100 : Number.NaN,
      }
    })
    .sort((a, b) => b.nA + b.nB - (a.nA + a.nB))
    .slice(0, max)
}
