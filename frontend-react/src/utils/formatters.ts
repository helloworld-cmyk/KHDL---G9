import { MISSING_TEXT } from '../config';

export function isMissing(v: any): boolean {
  return v === null || v === undefined || (typeof v === 'number' && Number.isNaN(v));
}

export function fmt(v: any, suffix = '', group = true): string {
  if (isMissing(v)) {
    return MISSING_TEXT;
  }
  if (typeof v === 'boolean') {
    return v ? 'Có' : 'Không';
  }
  if (typeof v === 'number') {
    if (Number.isInteger(v)) {
      return group ? `${v.toLocaleString('en-US')}${suffix}` : `${v}${suffix}`;
    }
    return `${v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${suffix}`;
  }
  if (Array.isArray(v)) {
    return v.length > 0 ? v.join(', ') : 'Không có';
  }
  return `${v}${suffix}`;
}

export function pct(x: number | null | undefined): string {
  if (isMissing(x)) {
    return MISSING_TEXT;
  }
  return `${((x as number) * 100).toFixed(1)}%`;
}

/** Số nguyên có dấu phân cách hàng nghìn; trả MISSING_TEXT nếu không phải số hữu hạn. */
export function fmtInt(x: number | null | undefined): string {
  if (isMissing(x) || !Number.isFinite(x as number)) {
    return MISSING_TEXT;
  }
  return Math.round(x as number).toLocaleString('en-US');
}

/** Phần trăm đã nhân 100, kèm dấu +/- cho biến động tăng/giảm. */
export function fmtSignedPct(x: number | null | undefined, digits = 1): string {
  if (isMissing(x) || !Number.isFinite(x as number)) {
    return MISSING_TEXT;
  }
  const value = x as number;
  return `${value >= 0 ? '+' : ''}${value.toFixed(digits)}%`;
}

/** Nhãn trục log10: nhận số mũ, trả giá trị thực đã rút gọn (1k, 12k, 1.2M…). */
export function fmtLogTick(exponent: number): string {
  const value = 10 ** exponent;
  if (!Number.isFinite(value)) return MISSING_TEXT;
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(value >= 10_000 ? 0 : 1)}k`;
  return `${Math.round(value)}`;
}

export function capabilityOk(caps: any, name: string, defaultValue = true): boolean {
  if (!caps) return defaultValue;
  const v = caps[name];
  if (v === undefined) return defaultValue;
  if (typeof v === 'object' && v !== null) {
    if ('available' in v) return Boolean(v.available);
    if ('enabled' in v) return Boolean(v.enabled);
    return true;
  }
  return Boolean(v);
}

export function dataFingerprint(health: any): string | null {
  return health?.data_fingerprint || health?.data_version || null;
}

/** Chỉ số mặc định khi chọn thành phố: AADT nếu có, nếu không thì chỉ số đầu tiên. */
export function defaultMetric(metricTypes: string[] | undefined): string {
  if (!metricTypes || metricTypes.length === 0) return 'AADT';
  return metricTypes.includes('AADT') ? 'AADT' : metricTypes[0];
}
