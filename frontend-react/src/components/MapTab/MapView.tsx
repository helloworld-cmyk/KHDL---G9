import React, { useState, useEffect, useRef, useMemo } from 'react';
import { TrafficRow, FilterState, CityMeta, NetworkAadtFeature } from '../../types';
import { MapLegend, NetworkAadtLegend, LISA_COLORS, CLUSTER_PAL } from './MapLegend';
import { apiClient } from '../../services/apiClient';
import {
  NETWORK_LOW_CONFIDENCE_COLOR,
  NETWORK_LOW_POINT_COLOR,
  NETWORK_OUT_OF_SCOPE_COLOR,
  geometryLines,
  isNetworkLowConfidenceType,
  networkColor,
  networkDomain,
  networkLowConfidenceCoverage,
  networkStats
} from '../../utils/geo';
import { RotateCcw, AlertTriangle, Info, X } from 'lucide-react';

/** Một điểm phủ lên bản đồ (màn hình F8: trạm tô theo V/C, nút của lát cắt). */
export interface MapOverlayPoint {
  id: string;
  lat: number;
  lon: number;
  color: string;
  radius?: number;
  stroke?: string;
  weight?: number;
  fillOpacity?: number;
  tooltip?: string;
  onClick?: () => void;
}

/** Một đường phủ lên bản đồ (F8: cạnh của lát cắt tô đậm). */
export interface MapOverlayLine {
  id: string;
  positions: [number, number][];
  color: string;
  weight?: number;
  opacity?: number;
  dashArray?: string;
  tooltip?: string;
}

export interface MapOverlay {
  points?: MapOverlayPoint[];
  lines?: MapOverlayLine[];
}

interface MapViewProps {
  rows?: TrafficRow[];
  filters?: FilterState;
  cityMeta: CityMeta;
  onSelectPoint?: (point: TrafficRow) => void;
  selectedPoint?: TrafficRow | null;
  /** Lớp do màn hình tự dựng (F8). Đã có màu và tooltip, MapView chỉ vẽ. */
  overlay?: MapOverlay;
  /** Chú giải thay cho chú giải mặc định của tab Bản đồ. */
  legend?: React.ReactNode;
  /** true: chỉ giữ chọn nền bản đồ + reset view (dùng cho màn hình F8). */
  minimalControls?: boolean;
  height?: number;
}

const fmtNum = (v: number | null | undefined): string =>
  v === null || v === undefined || !Number.isFinite(Number(v))
    ? '—'
    : Math.round(Number(v)).toLocaleString('en-US');

// Columns of /layers/graph (GraphProperties); mock data still uses the short names.
const GRAPH_COLS = ['betweenness_length', 'degree_avg', 'closeness_avg', 'intersection_density_300m'] as const;
type GraphCol = (typeof GRAPH_COLS)[number];
const GRAPH_MOCK_NAMES: Record<GraphCol, string> = {
  betweenness_length: 'betweenness',
  degree_avg: 'degree',
  closeness_avg: 'closeness',
  intersection_density_300m: 'density'
};
const graphValue = (r: Record<string, any>, col: GraphCol): number | null => {
  const raw = r[col] ?? r[GRAPH_MOCK_NAMES[col]];
  const v = raw === null || raw === undefined ? NaN : Number(raw);
  return Number.isFinite(v) ? v : null;
};

export const BASEMAPS: Record<
  string,
  {
    name: string;
    url: string;
    attribution: string;
    maxZoom: number;
    subdomains?: string;
  }
> = {
  osm: {
    name: 'OpenStreetMap (Miễn phí, Không cần Key)',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors',
    maxZoom: 19
  },
  esri_gray: {
    name: 'Esri Light Gray (Sạch, Tối ưu cho GIS)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ',
    maxZoom: 16
  },
  osm_hot: {
    name: 'OSM Humanitarian (Màu ấm)',
    url: 'https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    maxZoom: 19,
    subdomains: 'abc'
  }
};

const networkTooltip = (p: NetworkAadtFeature['properties']): string => {
  const head = `<strong>${p.edge_id}</strong> · ${p.osm_type || '—'}`;
  if (!p.trong_pham_vi || p.predicted_aadt === null) {
    return `${head}<br/><span style="color:#b45309">Ngoài phạm vi model</span> — loại đường chưa đủ máy đếm`;
  }
  const coverage = networkLowConfidenceCoverage(p.osm_type);
  const lowConfidence =
    coverage !== null
      ? `<br/><span style="color:#6d28d9">Khoảng kém tin cậy</span> — độ phủ spatial loại đường ${coverage.toFixed(1).replace('.', ',')}% &lt; 75%`
      : '';
  const lowPoint = p.do_tin_cay_thap
    ? '<br/><span style="color:#b45309">Dự báo kém tin cậy</span> — ở thành phố này loại đường hay có dự báo lệch khỏi khoảng 80%'
    : '';
  return (
    `${head}<br/>Dự báo: <strong>${fmtNum(p.predicted_aadt)}</strong> xe/ngày` +
    `<br/>Khoảng 80%: ${fmtNum(p.q10)} – ${fmtNum(p.q90)}` +
    lowConfidence +
    lowPoint
  );
};

export const MapView: React.FC<MapViewProps> = ({
  rows = [],
  filters,
  cityMeta,
  onSelectPoint,
  selectedPoint = null,
  overlay,
  legend,
  minimalControls = false,
  height = 540
}) => {
  const [enrichedRows, setEnrichedRows] = useState<TrafficRow[]>(rows);
  const [isLoadingLayers, setIsLoadingLayers] = useState(false);
  const [layerError, setLayerError] = useState<string | null>(null);

  // ---- F1: lớp AADT toàn mạng (7.8) ----
  const [networkEdges, setNetworkEdges] = useState<NetworkAadtFeature[] | null>(null);
  const [networkMeta, setNetworkMeta] = useState<{ total: number; truncated: boolean } | null>(null);
  const [isLoadingNetwork, setIsLoadingNetwork] = useState(false);
  const [networkError, setNetworkError] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<NetworkAadtFeature | null>(null);

  const networkOn = Boolean(filters?.show_network);
  const networkStatsValue = useMemo(
    () => (networkEdges ? networkStats(networkEdges) : null),
    [networkEdges]
  );
  const selectedEdgeCoverage = selectedEdge
    ? networkLowConfidenceCoverage(selectedEdge.properties.osm_type)
    : null;

  // Available color modes based on filter checkboxes
  const activeModes = useMemo(() => {
    const list = ['Traffic (AADT)'];
    if (filters?.show_cluster) list.push('Cluster');
    if (filters?.show_lisa) list.push('LISA');
    if (filters?.show_graph) list.push('Graph');
    return list;
  }, [filters?.show_cluster, filters?.show_lisa, filters?.show_graph]);

  const [colorMode, setColorMode] = useState<string>('Traffic (AADT)');
  const [graphCol, setGraphCol] = useState<GraphCol>('betweenness_length');
  const [selectedBasemap, setSelectedBasemap] = useState<string>('osm');

  // Auto-switch to active layer mode if activated
  useEffect(() => {
    if (activeModes.length > 1) {
      setColorMode(activeModes[activeModes.length - 1]);
    } else {
      setColorMode('Traffic (AADT)');
    }
  }, [activeModes]);

  // Fetch layer data and merge by location_id
  useEffect(() => {
    let cancelled = false;

    async function loadLayers() {
      if (!filters || (!filters.show_cluster && !filters.show_lisa && !filters.show_graph)) {
        // Tắt hết lớp thì bỏ luôn thông báo lỗi của lần tải trước.
        setEnrichedRows(rows);
        setLayerError(null);
        setIsLoadingLayers(false);
        return;
      }

      setIsLoadingLayers(true);
      setLayerError(null);
      let merged = [...rows];
      const failed: string[] = [];
      const wanted: Array<['clusters' | 'lisa' | 'graph', boolean | undefined]> = [
        ['clusters', filters.show_cluster],
        ['lisa', filters.show_lisa],
        ['graph', filters.show_graph]
      ];

      // Mỗi lớp tải riêng: một lớp lỗi (ví dụ thành phố không có LISA) không làm mất các lớp khác.
      for (const [name, on] of wanted) {
        if (!on) continue;
        try {
          const feats = await apiClient.layer(name, {
            city: filters.city,
            year: filters.year,
            limit: filters.limit
          });
          const map = new Map(feats.map((f) => [f.location_id, f]));
          // the row's own fields win: layer properties (value, metric_type, flags) are AADT-only
          merged = merged.map((r) => ({ ...map.get(r.location_id), ...r }));
        } catch (err: any) {
          failed.push(`${name}: ${err?.message || 'Lỗi mạng'}`);
        }
      }

      if (!cancelled) {
        setEnrichedRows(merged);
        setLayerError(failed.length ? `Không tải được layer ${failed.join('; ')}` : null);
        setIsLoadingLayers(false);
      }
    }

    loadLayers();

    return () => {
      cancelled = true;
    };
  }, [
    rows,
    filters?.city,
    filters?.year,
    filters?.show_cluster,
    filters?.show_lisa,
    filters?.show_graph,
    filters?.limit
  ]);

  // F1: tải mọi cạnh của mạng drive, kèm dự báo + khoảng 80% (CQR).
  useEffect(() => {
    if (!networkOn || !filters) {
      setNetworkEdges(null);
      setNetworkMeta(null);
      setNetworkError(null);
      setIsLoadingNetwork(false);
      return;
    }

    let cancelled = false;
    setIsLoadingNetwork(true);
    setNetworkError(null);
    setSelectedEdge(null);

    apiClient
      .networkAadt(filters.city)
      .then((res) => {
        if (!cancelled) {
          setNetworkEdges(res.features);
          setNetworkMeta({ total: res.total, truncated: res.truncated });
        }
      })
      .catch((err: any) => {
        if (!cancelled) {
          setNetworkEdges([]);
          setNetworkMeta(null);
          setNetworkError(`Không tải được lớp AADT toàn mạng (F1): ${err.message || 'Lỗi mạng'}`);
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoadingNetwork(false);
      });

    return () => {
      cancelled = true;
    };
  }, [networkOn, filters?.city]);

  // Map DOM container
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const leafletMapRef = useRef<any>(null);
  const markersLayerRef = useRef<any>(null);
  const networkLayerRef = useRef<any>(null);
  const networkSelectRef = useRef<any>(null);
  const networkRendererRef = useRef<any>(null);
  const overlayLayerRef = useRef<any>(null);
  const tileLayerRef = useRef<any>(null);
  const lastCenterKeyRef = useRef<string>('');

  // Màn hình chỉ có lớp phủ (F8) và thành phố thiếu center (cities_metadata.csv):
  // lấy trung bình toạ độ các điểm của lớp phủ làm tâm. Trung bình ổn định khi
  // danh sách trạm bị sắp lại vì đổi K.
  const overlayCenter = useMemo((): [number, number] | null => {
    const points = (overlay?.points ?? []).filter(
      (p) => Number.isFinite(p.lat) && Number.isFinite(p.lon)
    );
    if (points.length > 0) {
      return [
        points.reduce((sum, p) => sum + p.lat, 0) / points.length,
        points.reduce((sum, p) => sum + p.lon, 0) / points.length
      ];
    }
    const line = overlay?.lines?.find((l) => l.positions?.length > 0);
    return line ? [line.positions[0][0], line.positions[0][1]] : null;
  }, [overlay]);

  // Default Center
  const defaultCenter = useMemo((): [number, number] => {
    if (cityMeta.center) {
      return [cityMeta.center[1], cityMeta.center[0]]; // [lat, lon]
    }
    if (rows.length > 0) {
      const lats = rows.map((r) => r.lat).sort((a, b) => a - b);
      const lons = rows.map((r) => r.lon).sort((a, b) => a - b);
      return [lats[Math.floor(lats.length / 2)], lons[Math.floor(lons.length / 2)]];
    }
    if (overlayCenter) return overlayCenter;
    return [51.5072, -0.1276];
  }, [cityMeta.center, rows, overlayCenter]);

  // Initialize Leaflet map
  useEffect(() => {
    const L = (window as any).L;
    if (!L || !mapContainerRef.current) return;

    const centerKey = `${defaultCenter[0].toFixed(4)},${defaultCenter[1].toFixed(4)}`;

    if (!leafletMapRef.current) {
      const map = L.map(mapContainerRef.current, {
        center: defaultCenter,
        zoom: 11,
        zoomControl: true
      });
      lastCenterKeyRef.current = centerKey;

      const provider = BASEMAPS[selectedBasemap] || BASEMAPS.osm;
      const tileLayer = L.tileLayer(provider.url, {
        attribution: provider.attribution,
        maxZoom: provider.maxZoom,
        subdomains: provider.subdomains || 'abc'
      }).addTo(map);

      tileLayerRef.current = tileLayer;

      // Thứ tự chồng lớp: mạng đường F1 (dưới) → điểm trạm → lớp của màn hình (trên).
      networkLayerRef.current = L.layerGroup().addTo(map);
      networkSelectRef.current = L.layerGroup().addTo(map);
      // F1 draws up to 30k edges: one canvas instead of one SVG element per edge.
      networkRendererRef.current = L.canvas({ padding: 0.5 });
      markersLayerRef.current = L.layerGroup().addTo(map);
      overlayLayerRef.current = L.layerGroup().addTo(map);
      leafletMapRef.current = map;
    } else if (lastCenterKeyRef.current !== centerKey) {
      // Chỉ đổi tâm khi toạ độ thật sự đổi: đổi K/sắp lại trạm không làm bản đồ nhảy.
      leafletMapRef.current.setView(defaultCenter, 11);
      lastCenterKeyRef.current = centerKey;
    }
  }, [defaultCenter]);

  // Route đổi → component unmount: hủy map để không rò rỉ DOM/lắng nghe.
  useEffect(
    () => () => {
      if (leafletMapRef.current) {
        leafletMapRef.current.remove();
        leafletMapRef.current = null;
        markersLayerRef.current = null;
        networkLayerRef.current = null;
        networkSelectRef.current = null;
        networkRendererRef.current = null;
        overlayLayerRef.current = null;
        tileLayerRef.current = null;
      }
    },
    []
  );

  // Handle basemap tile layer change
  useEffect(() => {
    const L = (window as any).L;
    if (!leafletMapRef.current || !L) return;

    if (tileLayerRef.current) {
      leafletMapRef.current.removeLayer(tileLayerRef.current);
    }

    const provider = BASEMAPS[selectedBasemap] || BASEMAPS.osm;
    const tileLayer = L.tileLayer(provider.url, {
      attribution: provider.attribution,
      maxZoom: provider.maxZoom,
      subdomains: provider.subdomains || 'abc'
    }).addTo(leafletMapRef.current);

    tileLayer.bringToBack();
    tileLayerRef.current = tileLayer;
  }, [selectedBasemap]);

  // Range of the selected graph column over the points on the map
  const graphRange = useMemo(() => {
    let min = Infinity;
    let max = -Infinity;
    for (const r of enrichedRows) {
      const v = graphValue(r, graphCol);
      if (v === null) continue;
      if (v < min) min = v;
      if (v > max) max = v;
    }
    return Number.isFinite(min) ? { min, max } : { min: 0, max: 0 };
  }, [enrichedRows, graphCol]);

  // Compute color & radius for each point
  const getColor = (r: TrafficRow, mode: string) => {
    if (mode === 'Graph') {
      const v = graphValue(r, graphCol);
      if (v === null) {
        return '#94a3b8'; // gray for missing
      }
      // Green to red, scaled to the range of the points on the map (the columns are not 0-1)
      const span = graphRange.max - graphRange.min;
      const norm = span > 0 ? Math.max(0, Math.min(1, (v - graphRange.min) / span)) : 0.5;
      const red = Math.round(255 * norm);
      const green = Math.round(180 * (1 - norm));
      return `rgb(${red}, ${green}, 40)`;
    }

    if (mode === 'Cluster') {
      const cid = r.cluster_id;
      if (cid === null || cid === undefined || Number.isNaN(Number(cid))) {
        return '#64748b';
      }
      return CLUSTER_PAL[Math.abs(Number(cid)) % CLUSTER_PAL.length];
    }

    if (mode === 'LISA') {
      const q = r.lisa_quadrant;
      if (q && q in LISA_COLORS) {
        return LISA_COLORS[q];
      }
      return '#94a3b8';
    }

    // Default Traffic AADT (Log scale blue -> red); a missing value is gray, not 0
    if (r.value === null || r.value === undefined || !Number.isFinite(Number(r.value))) {
      return '#94a3b8';
    }
    const logVal = Math.log10(Math.max(1, Number(r.value)));
    const norm = Math.max(0, Math.min(1, (logVal - 2.5) / 3.0));
    const red = Math.round(255 * norm);
    const blue = Math.round(255 * (1 - norm));
    return `rgb(${red}, 60, ${blue})`;
  };

  const getRadius = (r: TrafficRow, mode: string) => {
    const value = Number(r.value);
    const logVal = Math.log10(Math.max(1, Number.isFinite(value) ? value : 1));
    let rad = Math.max(4, Math.min(12, logVal * 2.2));
    if (mode === 'LISA' && r.lisa_quadrant && r.lisa_quadrant !== 'Not Significant') {
      rad *= 1.6;
    }
    return rad;
  };

  // Render Leaflet markers
  useEffect(() => {
    const L = (window as any).L;
    if (!leafletMapRef.current || !markersLayerRef.current || !L) return;

    markersLayerRef.current.clearLayers();
    if (!filters) return;

    // Check if points should be drawn
    const hasActiveLayer = filters.show_cluster || filters.show_lisa || filters.show_graph;
    if (!filters.show_points && !hasActiveLayer) {
      return;
    }

    for (const r of enrichedRows) {
      const color = getColor(r, colorMode);
      const radius = getRadius(r, colorMode);
      const isSelected = selectedPoint?.location_id === r.location_id;

      const marker = L.circleMarker([r.lat, r.lon], {
        radius: isSelected ? radius + 4 : radius,
        fillColor: color,
        color: isSelected ? '#000000' : '#ffffff',
        weight: isSelected ? 2.5 : 1,
        opacity: 0.9,
        fillOpacity: 0.8
      });

      marker.bindTooltip(`<strong>${r.location_id}</strong><br/>${fmtNum(r.value)} veh/day`, {
        direction: 'top',
        offset: [0, -5]
      });

      marker.on('click', () => {
        onSelectPoint?.(r);
      });

      markersLayerRef.current.addLayer(marker);
    }
  }, [enrichedRows, colorMode, graphCol, selectedPoint, filters, onSelectPoint]);

  // Vẽ lớp F1: cạnh trong phạm vi tô theo AADT, cạnh ngoài phạm vi tô xám.
  useEffect(() => {
    const L = (window as any).L;
    const group = networkLayerRef.current;
    if (!L || !group) return;

    group.clearLayers();
    if (!networkEdges || networkEdges.length === 0) return;

    const domain = networkDomain(networkEdges);
    const renderer = networkRendererRef.current ?? undefined;

    for (const feature of networkEdges) {
      const p = feature.properties;
      const lines = geometryLines(feature.geometry);
      const inScope = p.trong_pham_vi && p.predicted_aadt != null;
      const color = inScope ? networkColor(p.predicted_aadt, domain) : NETWORK_OUT_OF_SCOPE_COLOR;
      // Loại đường có độ phủ spatial < 75% vẫn có dự báo nhưng khoảng kém tin cậy:
      // vẽ viền tím đứt nét dưới cạnh để khác cả cạnh thường lẫn cạnh xám ngoài phạm vi.
      const lowConfidence = inScope && isNetworkLowConfidenceType(p.osm_type);
      const lowPoint = inScope && Boolean(p.do_tin_cay_thap);

      for (const positions of lines) {
        if (lowConfidence) {
          const casing = L.polyline(positions, {
            renderer,
            color: NETWORK_LOW_CONFIDENCE_COLOR,
            weight: 7,
            opacity: 0.85,
            dashArray: '6 4',
            lineCap: 'round'
          });
          casing.bindTooltip(networkTooltip(p), { sticky: true });
          casing.on('click', () => setSelectedEdge(feature));
          group.addLayer(casing);
        }

        // Cạnh do_tin_cay_thap giữ màu dự báo nhưng mảnh và mờ hơn, để không che các cạnh khác.
        const line = L.polyline(positions, {
          renderer,
          color,
          weight: lowPoint ? 2 : inScope ? 3.5 : 2,
          opacity: lowPoint ? 0.35 : inScope ? 0.9 : 0.7,
          dashArray: inScope ? undefined : '5 5',
          lineCap: 'round'
        });
        line.bindTooltip(networkTooltip(p), { sticky: true });
        line.on('click', () => setSelectedEdge(feature));
        group.addLayer(line);
      }
    }
  }, [networkEdges]);

  // Cạnh đang chọn vẽ ở lớp riêng phía trên: chọn cạnh không phải vẽ lại cả mạng.
  useEffect(() => {
    const L = (window as any).L;
    const group = networkSelectRef.current;
    if (!L || !group) return;
    group.clearLayers();
    if (!selectedEdge) return;
    for (const positions of geometryLines(selectedEdge.geometry)) {
      group.addLayer(
        L.polyline(positions, { color: '#0f172a', weight: 6, opacity: 0.95, lineCap: 'round', interactive: false })
      );
    }
  }, [selectedEdge]);

  // Vẽ lớp do màn hình tự dựng (F8): cạnh lát cắt trước, điểm ở trên.
  useEffect(() => {
    const L = (window as any).L;
    const group = overlayLayerRef.current;
    if (!L || !group) return;

    group.clearLayers();
    if (!overlay) return;

    for (const line of overlay.lines || []) {
      if (!line.positions || line.positions.length < 2) continue;
      const polyline = L.polyline(line.positions, {
        color: line.color,
        weight: line.weight ?? 5,
        opacity: line.opacity ?? 0.95,
        dashArray: line.dashArray,
        lineCap: 'round'
      });
      if (line.tooltip) polyline.bindTooltip(line.tooltip, { sticky: true });
      group.addLayer(polyline);
    }

    for (const point of overlay.points || []) {
      if (!Number.isFinite(point.lat) || !Number.isFinite(point.lon)) continue;
      const marker = L.circleMarker([point.lat, point.lon], {
        radius: point.radius ?? 6,
        fillColor: point.color,
        color: point.stroke ?? '#ffffff',
        weight: point.weight ?? 1.5,
        opacity: 0.95,
        fillOpacity: point.fillOpacity ?? 0.85
      });
      if (point.tooltip) marker.bindTooltip(point.tooltip, { direction: 'top', offset: [0, -4] });
      if (point.onClick) marker.on('click', point.onClick);
      group.addLayer(marker);
    }
  }, [overlay]);

  const handleResetView = () => {
    if (leafletMapRef.current) {
      leafletMapRef.current.setView(defaultCenter, 11);
    }
  };

  const noLayerActive =
    !!filters &&
    !filters.show_points &&
    !filters.show_cluster &&
    !filters.show_lisa &&
    !filters.show_graph &&
    !filters.show_network;

  const noNetworkGeometry =
    networkOn &&
    !!networkEdges &&
    networkEdges.length > 0 &&
    networkStatsValue?.withoutGeometry === networkEdges.length;

  return (
    <div className="space-y-4">
      {/* Control Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs flex flex-wrap items-center justify-between gap-4">
        {!minimalControls && (
          <div className="flex items-center space-x-3 text-xs">
            <span className="font-bold text-slate-700">Tô màu theo:</span>
            <div className="flex flex-wrap gap-1.5">
              {activeModes.map((m) => (
                <button
                  key={m}
                  onClick={() => setColorMode(m)}
                  className={`px-3 py-1.5 rounded-lg font-medium transition ${
                    colorMode === m
                      ? 'bg-blue-600 text-white shadow-2xs'
                      : 'bg-slate-100 hover:bg-slate-200 text-slate-700'
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Graph metric dropdown if Graph mode */}
        {!minimalControls && colorMode === 'Graph' && (
          <div className="flex items-center space-x-2 text-xs">
            <span className="font-semibold text-slate-600">Chỉ số graph:</span>
            <select
              value={graphCol}
              onChange={(e) => setGraphCol(e.target.value as GraphCol)}
              className="bg-slate-50 border border-slate-300 rounded px-2.5 py-1 text-xs font-semibold text-slate-800 focus:outline-none"
            >
              {GRAPH_COLS.map((col) => (
                <option key={col} value={col}>
                  {col}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Basemap Selector */}
        <div className="flex items-center space-x-2 text-xs">
          <span className="font-semibold text-slate-600">Nền bản đồ:</span>
          <select
            value={selectedBasemap}
            onChange={(e) => setSelectedBasemap(e.target.value)}
            className="bg-slate-50 border border-slate-300 rounded px-2.5 py-1 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            {Object.entries(BASEMAPS).map(([k, b]) => (
              <option key={k} value={k}>
                {b.name}
              </option>
            ))}
          </select>
        </div>

        {/* Reset View Button */}
        <button
          onClick={handleResetView}
          className="flex items-center space-x-1.5 text-xs text-slate-700 bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-lg border border-slate-300 font-medium transition"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Reset view</span>
        </button>
      </div>

      {layerError && (
        <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>{layerError}</span>
        </div>
      )}

      {networkError && (
        <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>{networkError}</span>
        </div>
      )}

      {noNetworkGeometry && (
        <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>
            Artifact <code>network_aadt</code> không có cột <code>geometry</code> nên chưa vẽ được cạnh
            trên bản đồ; số liệu vẫn tải được nhưng chỉ xem trong bảng.
          </span>
        </div>
      )}

      {noLayerActive && (
        <div className="bg-blue-50 border border-blue-200 text-blue-900 p-3 rounded-lg text-xs flex items-center space-x-2">
          <Info className="w-4 h-4 text-blue-600 flex-shrink-0" />
          <span>
            Chưa bật layer nào. Hãy bật <strong>Traffic points</strong>,{' '}
            <strong>AADT toàn mạng (F1)</strong> hoặc một lớp phân tích ở thanh bên.
          </span>
        </div>
      )}

      {/* Map Canvas Card */}
      <div
        className="relative bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden"
        style={{ height: `${height}px` }}
      >
        <div ref={mapContainerRef} className="w-full h-full z-0" />

        {/* Legend Overlay at bottom left */}
        <div className="absolute bottom-4 left-4 z-10 max-w-sm space-y-2">
          {legend ?? <MapLegend mode={colorMode} />}
          {networkOn && networkStatsValue && (
            <NetworkAadtLegend
              stats={networkStatsValue}
              total={networkMeta?.total}
              truncated={networkMeta?.truncated}
              loading={isLoadingNetwork}
            />
          )}
        </div>

        {/* Chi tiết cạnh F1 đang chọn: dự báo kèm khoảng 80% */}
        {networkOn && selectedEdge && (
          <div className="absolute bottom-4 right-4 z-10 w-64 rounded-lg border border-slate-200 bg-white/95 p-3 text-xs shadow-md backdrop-blur-xs">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-bold text-slate-800">{selectedEdge.properties.edge_id}</div>
                <div className="text-[11px] text-slate-500">
                  {selectedEdge.properties.osm_type || '—'}
                </div>
              </div>
              <button
                onClick={() => setSelectedEdge(null)}
                className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Đóng chi tiết cạnh"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            {selectedEdge.properties.trong_pham_vi && selectedEdge.properties.predicted_aadt != null ? (
              <>
                <dl className="mt-2 space-y-1 text-[11px]">
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">Dự báo</dt>
                    <dd className="font-mono font-semibold text-slate-900">
                      {fmtNum(selectedEdge.properties.predicted_aadt)} xe/ngày
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">Khoảng 80%</dt>
                    <dd className="font-mono text-slate-800">
                      {fmtNum(selectedEdge.properties.q10)} – {fmtNum(selectedEdge.properties.q90)}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">Độ rộng khoảng</dt>
                    <dd className="font-mono text-slate-800">
                      {selectedEdge.properties.q90 != null && selectedEdge.properties.q10 != null
                        ? fmtNum(selectedEdge.properties.q90 - selectedEdge.properties.q10)
                        : '—'}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">model_version</dt>
                    <dd className="truncate font-mono text-slate-600">
                      {selectedEdge.properties.model_version || '—'}
                    </dd>
                  </div>
                </dl>
                {selectedEdgeCoverage !== null && (
                  <p className="mt-2 rounded-md border border-violet-200 bg-violet-50 px-2 py-1.5 text-[10px] leading-snug text-violet-900">
                    <strong>Khoảng kém tin cậy:</strong> loại đường{' '}
                    <code>{selectedEdge.properties.osm_type}</code> có độ phủ spatial{' '}
                    {selectedEdgeCoverage.toFixed(1).replace('.', ',')}% &lt; 75%. Dự báo vẫn dùng được
                    nhưng khoảng 80% rộng hơn mặt bằng chung.
                  </p>
                )}
              </>
            ) : (
              <p className="mt-2 text-[11px] font-semibold text-amber-700">
                Ngoài phạm vi model — loại đường này chưa đủ máy đếm nên không dự báo.
              </p>
            )}
          </div>
        )}

        {/* Loading overlay if loading layers */}
        {(isLoadingLayers || isLoadingNetwork) && (
          <div className="absolute top-4 right-4 z-10 bg-white/90 backdrop-blur-xs px-3 py-1.5 rounded-md border border-slate-200 text-xs text-slate-600 font-medium shadow-sm flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping" />
            <span>{isLoadingNetwork ? 'Đang nạp lớp AADT toàn mạng…' : 'Đang nạp dữ liệu layer...'}</span>
          </div>
        )}
      </div>

      <div className="text-[11px] text-slate-500">
        Nền bản đồ: <strong>{BASEMAPS[selectedBasemap]?.name || 'OpenStreetMap'}</strong> (Miễn phí 100%, không yêu cầu API key). Click một điểm để xem popup chi tiết.
        {networkOn && ' Lớp F1 vẽ mọi cạnh của mạng drive: cạnh xám nằm ngoài phạm vi model, không có dự báo; viền tím đứt nét là loại đường có độ phủ spatial dưới 75% (khoảng kém tin cậy).'}
      </div>
    </div>
  );
};
