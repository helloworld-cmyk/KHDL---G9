const NUM = new Intl.NumberFormat('en-US')

export const isNum = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value)

export const fmtInt = (value: unknown): string =>
  isNum(value) ? NUM.format(Math.round(value)) : '—'

export const fmt1 = (value: unknown): string =>
  isNum(value) ? value.toLocaleString('en-US', { maximumFractionDigits: 1 }) : '—'

export const fmtPct = (value: unknown, digits = 1): string =>
  isNum(value) ? `${(value * 100).toFixed(digits)}%` : '—'

export const fmtSignedPct = (value: unknown, digits = 1): string =>
  isNum(value) ? `${value >= 0 ? '+' : ''}${value.toFixed(digits)}%` : '—'

export const fmtCompact = (value: number): string => {
  if (!Number.isFinite(value)) return '—'
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`
  if (value >= 1_000) return `${(value / 1_000).toFixed(value >= 10_000 ? 0 : 1)}k`
  return `${Math.round(value)}`
}

export const fmtLogTick = (value: number): string => fmtCompact(10 ** value)

export const median = (values: number[]): number => {
  if (!values.length) return NaN
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

export const quantile = (values: number[], q: number): number => {
  if (!values.length) return NaN
  const sorted = [...values].sort((a, b) => a - b)
  const pos = (sorted.length - 1) * q
  const base = Math.floor(pos)
  const rest = pos - base
  return sorted[base + 1] !== undefined
    ? sorted[base] + rest * (sorted[base + 1] - sorted[base])
    : sorted[base]
}

export const clamp = (value: number, min: number, max: number): number =>
  Math.min(max, Math.max(min, value))
