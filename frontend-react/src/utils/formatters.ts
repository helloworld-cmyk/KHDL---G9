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
