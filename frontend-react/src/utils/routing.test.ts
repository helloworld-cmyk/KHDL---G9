import { describe, expect, it } from 'vitest';
import { parseRoute, routeDef, routeHash, routeLabel } from './routing';

describe('parseRoute', () => {
  it('đọc hash chuẩn và hash rỗng', () => {
    expect(parseRoute('#/map')).toBe('map');
    expect(parseRoute('')).toBe('overview');
    expect(parseRoute(null)).toBe('overview');
    expect(parseRoute('#/')).toBe('overview');
  });

  it('nhận lối tắt F5, F8, F2 và bỏ query', () => {
    expect(parseRoute('#/f5')).toBe('quality');
    expect(parseRoute('#/f8')).toBe('bottleneck');
    expect(parseRoute('#/f2')).toBe('placement');
    expect(parseRoute('#/bottleneck?city=London')).toBe('bottleneck');
  });

  it('route lạ rơi về mặc định thay vì trắng trang', () => {
    expect(parseRoute('#/khong-ton-tai')).toBe('overview');
    expect(parseRoute('#/context/../x')).toBe('overview');
  });

  it('routeHash và nhãn khớp bảng route', () => {
    expect(routeHash('bottleneck')).toBe('#/bottleneck');
    expect(routeLabel('bottleneck')).toBe('Điểm nghẽn tiềm năng');
    expect(routeDef('placement').code).toBe('F2');
    expect(routeDef('quality').code).toBe('F5');
  });
});
