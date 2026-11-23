export const NO_INFO = 'chưa có thông tin';

export function parseUtc(text: string | null | undefined): Date | null {
  if (!text || typeof text !== 'string') return null;
  try {
    // If text doesn't contain time zone info, treat as UTC
    let str = text.trim();
    if (!str.endsWith('Z') && !str.includes('+') && !str.includes('-')) {
      str += 'Z';
    }
    const d = new Date(str);
    return Number.isNaN(d.getTime()) ? null : d;
  } catch {
    return null;
  }
}

export function toVn(text: string | null | undefined): Date | null {
  const d = parseUtc(text);
  if (!d) return null;
  // Vietnam is UTC+7
  const utcMillis = d.getTime() + d.getTimezoneOffset() * 60000;
  return new Date(utcMillis + 7 * 3600000);
}

export function fmtVn(text: string | null | undefined): string {
  if (!text) return NO_INFO;
  const vn = toVn(text);
  if (!vn) return text;

  const hours = String(vn.getHours()).padStart(2, '0');
  const minutes = String(vn.getMinutes()).padStart(2, '0');
  const day = String(vn.getDate()).padStart(2, '0');
  const month = String(vn.getMonth() + 1).padStart(2, '0');
  const year = vn.getFullYear();

  return `${hours}:${minutes} ${day}/${month}/${year}`;
}

export function secondsBetween(startText?: string | null, endText?: string | null): number | null {
  const a = parseUtc(startText);
  const b = parseUtc(endText);
  if (!a || !b) return null;
  return Math.max(0, (b.getTime() - a.getTime()) / 1000);
}

export function fmtDuration(seconds?: number | null): string {
  if (seconds === null || seconds === undefined) return '—';
  const total = Math.round(seconds);
  const m = Math.floor(total / 60);
  const s = total % 60;
  if (m > 0) {
    return `${m} phút ${s} giây`;
  }
  return `${s} giây`;
}
