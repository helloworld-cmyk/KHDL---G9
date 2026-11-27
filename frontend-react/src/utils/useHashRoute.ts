import { useCallback, useEffect, useState } from 'react';
import { parseRoute, RouteId, routeDef, routeHash } from './routing';

/**
 * Route hiện tại lấy từ `window.location.hash` (#/map, #/bottleneck…).
 * `navigate` đổi hash để nút Back/Forward của trình duyệt vẫn hoạt động.
 */
export function useHashRoute(): { route: RouteId; navigate: (id: RouteId) => void } {
  const [route, setRoute] = useState<RouteId>(() =>
    parseRoute(typeof window === 'undefined' ? '' : window.location.hash)
  );

  useEffect(() => {
    const onHashChange = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener('hashchange', onHashChange);

    // Vào trang không có hash: ghi hash mặc định để URL luôn chia sẻ được.
    if (!window.location.hash) {
      window.history.replaceState(null, '', routeHash(parseRoute('')));
    }
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    document.title = `${routeDef(route).label} · Dashboard AADT`;
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [route]);

  const navigate = useCallback((id: RouteId) => {
    const next = routeHash(id);
    if (window.location.hash === next) {
      setRoute(id);
    } else {
      window.location.hash = next;
    }
  }, []);

  return { route, navigate };
}
