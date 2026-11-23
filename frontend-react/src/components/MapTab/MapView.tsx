import React, { useState, useEffect, useRef, useMemo } from 'react';
import { TrafficRow, FilterState, CityMeta } from '../../types';
import { MapLegend, LISA_COLORS, CLUSTER_PAL } from './MapLegend';
import { apiClient } from '../../services/apiClient';
import { RotateCcw, AlertTriangle, Info } from 'lucide-react';

interface MapViewProps {
  rows: TrafficRow[];
  filters: FilterState;
  cityMeta: CityMeta;
  onSelectPoint: (point: TrafficRow) => void;
  selectedPoint: TrafficRow | null;
}

const GRAPH_COLS = ['betweenness', 'degree', 'closeness', 'density'] as const;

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

export const MapView: React.FC<MapViewProps> = ({
  rows,
  filters,
  cityMeta,
  onSelectPoint,
  selectedPoint
}) => {
  const [enrichedRows, setEnrichedRows] = useState<TrafficRow[]>(rows);
  const [isLoadingLayers, setIsLoadingLayers] = useState(false);
  const [layerError, setLayerError] = useState<string | null>(null);

  // Available color modes based on filter checkboxes
  const activeModes = useMemo(() => {
    const list = ['Traffic (AADT)'];
    if (filters.show_cluster) list.push('Cluster');
    if (filters.show_lisa) list.push('LISA');
    if (filters.show_graph) list.push('Graph');
    return list;
  }, [filters.show_cluster, filters.show_lisa, filters.show_graph]);

  const [colorMode, setColorMode] = useState<string>('Traffic (AADT)');
  const [graphCol, setGraphCol] = useState<'betweenness' | 'degree' | 'closeness' | 'density'>('betweenness');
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
      if (!filters.show_cluster && !filters.show_lisa && !filters.show_graph) {
        setEnrichedRows(rows);
        return;
      }

      setIsLoadingLayers(true);
      setLayerError(null);
      let merged = [...rows];

      try {
        if (filters.show_cluster) {
          const clusterFeats = await apiClient.layer('clusters', {
            city: filters.city,
            year: filters.year,
            limit: filters.limit
          });
          const map = new Map(clusterFeats.map((c) => [c.location_id, c]));
          merged = merged.map((r) => ({ ...r, ...map.get(r.location_id) }));
        }

        if (filters.show_lisa) {
          const lisaFeats = await apiClient.layer('lisa', {
            city: filters.city,
            year: filters.year,
            limit: filters.limit
          });
          const map = new Map(lisaFeats.map((l) => [l.location_id, l]));
          merged = merged.map((r) => ({ ...r, ...map.get(r.location_id) }));
        }

        if (filters.show_graph) {
          const graphFeats = await apiClient.layer('graph', {
            city: filters.city,
            year: filters.year,
            limit: filters.limit
          });
          const map = new Map(graphFeats.map((g) => [g.location_id, g]));
          merged = merged.map((r) => ({ ...r, ...map.get(r.location_id) }));
        }

        if (!cancelled) {
          setEnrichedRows(merged);
        }
      } catch (err: any) {
        if (!cancelled) {
          setLayerError(`Không tải được layer: ${err.message || 'Lỗi mạng'}`);
          setEnrichedRows(rows);
        }
      } finally {
        if (!cancelled) setIsLoadingLayers(false);
      }
    }

    loadLayers();

    return () => {
      cancelled = true;
    };
  }, [rows, filters.city, filters.year, filters.show_cluster, filters.show_lisa, filters.show_graph, filters.limit]);

  // Map DOM container
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const leafletMapRef = useRef<any>(null);
  const markersLayerRef = useRef<any>(null);
  const tileLayerRef = useRef<any>(null);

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
    return [51.5072, -0.1276];
  }, [cityMeta.center, rows]);

  // Initialize Leaflet map
  useEffect(() => {
    const L = (window as any).L;
    if (!L || !mapContainerRef.current) return;

    if (!leafletMapRef.current) {
      const map = L.map(mapContainerRef.current, {
        center: defaultCenter,
        zoom: 11,
        zoomControl: true
      });

      const provider = BASEMAPS[selectedBasemap] || BASEMAPS.osm;
      const tileLayer = L.tileLayer(provider.url, {
        attribution: provider.attribution,
        maxZoom: provider.maxZoom,
        subdomains: provider.subdomains || 'abc'
      }).addTo(map);

      tileLayerRef.current = tileLayer;

      const markersGroup = L.layerGroup().addTo(map);
      leafletMapRef.current = map;
      markersLayerRef.current = markersGroup;
    } else {
      leafletMapRef.current.setView(defaultCenter, 11);
    }
  }, [defaultCenter]);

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

  // Compute color & radius for each point
  const getColor = (r: TrafficRow, mode: string) => {
    if (mode === 'Graph') {
      const v = Number(r[graphCol]);
      if (Number.isNaN(v) || v === null || v === undefined) {
        return '#94a3b8'; // gray for missing
      }
      // Green to red interpolation
      const norm = Math.max(0, Math.min(1, v));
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

    // Default Traffic AADT (Log scale blue -> red)
    const logVal = Math.log10(Math.max(1, r.value));
    const norm = Math.max(0, Math.min(1, (logVal - 2.5) / 3.0));
    const red = Math.round(255 * norm);
    const blue = Math.round(255 * (1 - norm));
    return `rgb(${red}, 60, ${blue})`;
  };

  const getRadius = (r: TrafficRow, mode: string) => {
    const logVal = Math.log10(Math.max(1, r.value));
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

      marker.bindTooltip(`<strong>${r.location_id}</strong><br/>${r.value.toLocaleString()} veh/day`, {
        direction: 'top',
        offset: [0, -5]
      });

      marker.on('click', () => {
        onSelectPoint(r);
      });

      markersLayerRef.current.addLayer(marker);
    }
  }, [enrichedRows, colorMode, graphCol, selectedPoint, filters.show_points, filters.show_cluster, filters.show_lisa, filters.show_graph]);

  const handleResetView = () => {
    if (leafletMapRef.current) {
      leafletMapRef.current.setView(defaultCenter, 11);
    }
  };

  const noLayerActive = !filters.show_points && !filters.show_cluster && !filters.show_lisa && !filters.show_graph;

  return (
    <div className="space-y-4">
      {/* Control Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs flex flex-wrap items-center justify-between gap-4">
        {/* Color Mode Radio */}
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

        {/* Graph metric dropdown if Graph mode */}
        {colorMode === 'Graph' && (
          <div className="flex items-center space-x-2 text-xs">
            <span className="font-semibold text-slate-600">Chỉ số graph:</span>
            <select
              value={graphCol}
              onChange={(e) => setGraphCol(e.target.value as any)}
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

      {noLayerActive && (
        <div className="bg-blue-50 border border-blue-200 text-blue-900 p-3 rounded-lg text-xs flex items-center space-x-2">
          <Info className="w-4 h-4 text-blue-600 flex-shrink-0" />
          <span>
            Chưa bật layer nào. Hãy bật <strong>Traffic points</strong> hoặc một lớp phân tích ở thanh bên.
          </span>
        </div>
      )}

      {/* Map Canvas Card */}
      <div className="relative bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden h-[540px]">
        <div ref={mapContainerRef} className="w-full h-full z-0" />

        {/* Legend Overlay at bottom left */}
        <div className="absolute bottom-4 left-4 z-10 max-w-sm">
          <MapLegend mode={colorMode} />
        </div>

        {/* Loading overlay if loading layers */}
        {isLoadingLayers && (
          <div className="absolute top-4 right-4 z-10 bg-white/90 backdrop-blur-xs px-3 py-1.5 rounded-md border border-slate-200 text-xs text-slate-600 font-medium shadow-sm flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping" />
            <span>Đang nạp dữ liệu layer...</span>
          </div>
        )}
      </div>

      <div className="text-[11px] text-slate-500">
        Nền bản đồ: <strong>{BASEMAPS[selectedBasemap]?.name || 'OpenStreetMap'}</strong> (Miễn phí 100%, không yêu cầu API key). Click một điểm để xem popup chi tiết.
      </div>
    </div>
  );
};
