// Hash router tối giản cho dashboard: không thêm thư viện, giữ được URL chia sẻ được
// (?/hash) và không đụng tới server. LA-3.1.

export type RouteId =
  | 'overview'
  | 'map'
  | 'quality'
  | 'prediction'
  | 'pipeline'
  | 'context'
  | 'bottleneck'
  | 'placement';

export type RouteIcon = 'bar' | 'map' | 'activity' | 'sparkles' | 'workflow' | 'city' | 'gauge' | 'pin';

export interface RouteDef {
  id: RouteId;
  label: string;
  /** Nhóm trên thanh điều hướng: dữ liệu nền tảng hay màn hình quy hoạch (giai đoạn 3). */
  group: 'base' | 'planning';
  icon: RouteIcon;
  /** Mã chức năng trong kế hoạch (F5, F8…), nếu có. */
  code?: string;
}

export const ROUTES: RouteDef[] = [
  { id: 'overview', label: 'Tổng quan & EDA', group: 'base', icon: 'bar' },
  { id: 'map', label: 'Bản đồ (Web GIS)', group: 'base', icon: 'map' },
  { id: 'quality', label: 'Chất lượng trạm', group: 'base', icon: 'activity', code: 'F5' },
  { id: 'prediction', label: 'Dự báo AADT', group: 'base', icon: 'sparkles' },
  { id: 'pipeline', label: 'Tình trạng pipeline', group: 'base', icon: 'workflow' },
  { id: 'context', label: 'Bối cảnh thành phố', group: 'planning', icon: 'city' },
  { id: 'bottleneck', label: 'Điểm nghẽn tiềm năng', group: 'planning', icon: 'gauge', code: 'F8' },
  { id: 'placement', label: 'Gợi ý đặt máy đếm', group: 'planning', icon: 'pin', code: 'F2' }
];

// Chấp nhận cả đường dẫn cũ/lối tắt để link cũ không chết.
const ALIASES: Record<string, RouteId> = {
  '': 'overview',
  '/': 'overview',
  overview: 'overview',
  map: 'map',
  health: 'quality',
  quality: 'quality',
  f5: 'quality',
  prediction: 'prediction',
  predict: 'prediction',
  pipeline: 'pipeline',
  context: 'context',
  'city-context': 'context',
  bottleneck: 'bottleneck',
  f8: 'bottleneck',
  placement: 'placement',
  f2: 'placement'
};

export const DEFAULT_ROUTE: RouteId = 'overview';

/** Đọc hash thành route; hash lạ rơi về màn hình mặc định thay vì trắng trang. */
export function parseRoute(hash: string | null | undefined): RouteId {
  const raw = (hash || '').replace(/^#/, '');
  const path = raw.split('?')[0].split('/').filter(Boolean).join('/').toLowerCase();
  return ALIASES[path] ?? ALIASES[`/${path}`] ?? DEFAULT_ROUTE;
}

export function routeHash(id: RouteId): string {
  return `#/${id}`;
}

export function routeDef(id: RouteId): RouteDef {
  return ROUTES.find((r) => r.id === id) ?? ROUTES[0];
}

export function routeLabel(id: RouteId): string {
  return routeDef(id).label;
}
