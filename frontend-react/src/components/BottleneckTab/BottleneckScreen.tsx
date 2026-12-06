import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Gauge, RotateCcw, SlidersHorizontal } from 'lucide-react';
import type {
  BottleneckCutFeature,
  BottleneckNodeFeature,
  BottleneckNodeProperties,
  BottleneckStationFeature,
  CityMeta,
  FilterState,
  HealthResponse
} from '../../types';
import { ApiError, apiClient } from '../../services/apiClient';
import { capabilityOk, fmtInt } from '../../utils/formatters';
import { osmTypeLabel } from '../../utils/labels';
import {
  G_DEFAULT,
  G_MAX,
  G_MIN,
  K_DEFAULT,
  K_MAX,
  K_MIN,
  TOP_BOTTLENECKS,
  rankStations,
  stationsForMetric,
  vcColor,
  vcSummary,
  vcValues
} from '../../utils/bottleneck';
import { geometryLines, geometryPoint } from '../../utils/geo';
import { MapView } from '../MapTab/MapView';
import type { MapOverlay } from '../MapTab/MapView';
import { VcLegend } from '../MapTab/MapLegend';
import { CapabilityGate, ScreenFrame } from '../Screen/ScreenFrame';

interface BottleneckScreenProps {
  health: HealthResponse | null;
  cityMeta: CityMeta;
  filters: FilterState;
  refreshKey: number;
}

type Variant = 'co_nut' | 'chi_doan' | 'both';

const fmtVc = (v: number | null | undefined): string =>
  v === null || v === undefined || !Number.isFinite(v) ? '—' : v.toFixed(2);

const fmtPct = (v: number): string => `${(v * 100).toFixed(1)}%`;

const stationTooltip = (f: BottleneckStationFeature, g: number): string => {
  const p = f.properties;
  const vc = vcValues(p, g);
  const kind = vc.kind === 'nut' ? 'qua nút có đèn' : vc.kind === 'doan' ? 'giữa đoạn' : 'không tính được';
  return (
    `<strong>${p.location_id}</strong> · ${p.osm_type || '—'}<br/>` +
    `V/C dùng: <strong>${fmtVc(vc.vcUsed)}</strong> (${kind})<br/>` +
    `Giờ cao điểm: ${fmtInt(p.peak_vph)} xe/h · Khả năng: ${fmtInt(p.capacity_vph)} xe/h`
  );
};

const cutTooltip = (f: BottleneckCutFeature): string => {
  const p = f.properties;
  return (
    `<strong>Lát cắt ${p.zone_pair}</strong><br/>${p.bien_the === 'co_nut' ? 'Có giới hạn nút' : 'Chỉ đoạn'}` +
    `<br/>${p.edge_id ? `Cạnh ${p.edge_id}` : `Nút ${p.node_id || '—'}`}` +
    `<br/>Khả năng: ${fmtInt(p.capacity_vph)} xe/h` +
    (p.bridge ? '<br/>Cầu/đường vượt' : '') +
    (p.tunnel ? '<br/>Hầm' : '')
  );
};

/** Nhãn mức của nút cổ chai ẩn (F8 M3): 'chac' theo q10, 'co_the' theo dự báo trung tâm. */
const hiddenClassLabel = (value: BottleneckNodeFeature['properties']['nut_co_chai_an']): string =>
  value === 'chac' ? 'Chắc (q10 vẫn quá tải)' : value === 'co_the' ? 'Có thể (dự báo trung tâm)' : '—';

const nodeSourceLabel = (value: BottleneckNodeProperties['nguon_luu_luong']): string =>
  value === 'do_that' ? 'Lưu lượng đo thật' : 'Dự báo F1';

const nodeTooltip = (f: BottleneckNodeFeature): string => {
  const p = f.properties;
  return (
    `<strong>Nút ${p.node_id}</strong> · ${p.node_type || '—'} (${p.n_pha ?? '—'} pha)` +
    `<br/>Y: <strong>${fmtVc(p.y_critical)}</strong>` +
    (p.y_critical_q10 !== null ? ` · Y(q10): ${fmtVc(p.y_critical_q10)}` : '') +
    `<br/>V/C đoạn vào lớn nhất: ${fmtVc(p.max_vc_doan_vao)}` +
    `<br/>Nguồn: ${nodeSourceLabel(p.nguon_luu_luong)}`
  );
};

/**
 * LA-3.3 — Màn hình F8 "Điểm nghẽn tiềm năng" (7.3):
 * bản đồ trạm tô theo V/C, cạnh/nút của lát cắt tô đậm, thanh trượt K và g,
 * bảng 20 điểm nghẽn đầu kèm lý do, một dòng ghi chú giới hạn.
 */
export const BottleneckScreen: React.FC<BottleneckScreenProps> = ({
  health,
  cityMeta,
  filters,
  refreshKey
}) => {
  const [k, setK] = useState<number>(K_DEFAULT);
  const [g, setG] = useState<number>(G_DEFAULT);
  const [variant, setVariant] = useState<Variant>('co_nut');
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const [stations, setStations] = useState<BottleneckStationFeature[] | null>(null);
  const [stationsLoading, setStationsLoading] = useState(false);
  const [stationsError, setStationsError] = useState<string | null>(null);

  const [cuts, setCuts] = useState<BottleneckCutFeature[] | null>(null);
  const [cutsLoading, setCutsLoading] = useState(false);
  const [cutsError, setCutsError] = useState<string | null>(null);

  const [nodes, setNodes] = useState<BottleneckNodeFeature[] | null>(null);
  const [nodesLoading, setNodesLoading] = useState(false);
  const [nodesError, setNodesError] = useState<string | null>(null);
  const [showHiddenNodes, setShowHiddenNodes] = useState(true);

  const caps = health?.capabilities;
  const capabilityKnown = !!caps && 'bottleneck' in caps;
  const capOk = !capabilityKnown || capabilityOk(caps, 'bottleneck', false);
  // LA-4.1: chỉ hiện khối nút cổ chai ẩn khi release có artifact nodes.parquet.
  const nodesOk = capabilityOk(caps, 'bottleneck_nodes', false);

  const { city, year } = filters;

  // Đổi thành phố/năm thì bỏ dữ liệu cũ ngay, tránh vẽ trạm của thành phố trước lên bản đồ mới.
  useEffect(() => {
    setStations(null);
    setSelectedId(null);
  }, [city, year]);

  // Lát cắt không phụ thuộc năm nên chỉ bỏ khi đổi thành phố.
  useEffect(() => {
    setCuts(null);
  }, [city]);

  // Nút giao (M3) cũng không phụ thuộc năm.
  useEffect(() => {
    setNodes(null);
    setNodesError(null);
  }, [city]);

  // V/C ở trạm: K là query param để backend tính lại; đổi K thì gọi lại sau 250 ms.
  useEffect(() => {
    if (!capOk) {
      setStations(null);
      return;
    }
    let cancelled = false;
    setStationsLoading(true);
    setStationsError(null);

    const timer = window.setTimeout(() => {
      apiClient
        .bottleneckStations({ city, year, k })
        .then((res) => {
          if (!cancelled) setStations(res.features);
        })
        .catch((err: any) => {
          if (!cancelled) {
            setStations([]);
            setStationsError(
              err instanceof ApiError ? err.message : err?.message || 'Không tải được dữ liệu V/C'
            );
          }
        })
        .finally(() => {
          if (!cancelled) setStationsLoading(false);
        });
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [city, year, k, refreshKey, capOk]);

  // Lát cắt nhỏ nhất: không phụ thuộc năm; đổi biến thể thì lọc lại.
  useEffect(() => {
    if (!capOk) {
      setCuts(null);
      return;
    }
    let cancelled = false;
    setCutsLoading(true);
    setCutsError(null);

    apiClient
      .bottleneckCuts({ city, bien_the: null })
      .then((res) => {
        if (!cancelled) setCuts(res.features);
      })
      .catch((err: any) => {
        if (!cancelled) {
          setCuts([]);
          setCutsError(err instanceof ApiError ? err.message : err?.message || 'Không tải được lát cắt');
        }
      })
      .finally(() => {
        if (!cancelled) setCutsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [city, refreshKey, capOk]);

  // Nút giao M3: chỉ gọi khi capability bottleneck_nodes bật; thiếu artifact thì ẩn khối.
  useEffect(() => {
    if (!capOk || !nodesOk) {
      setNodes(null);
      setNodesError(null);
      return;
    }
    let cancelled = false;
    setNodesLoading(true);
    setNodesError(null);

    apiClient
      .bottleneckNodes({ city })
      .then((res) => {
        if (!cancelled) setNodes(res.features);
      })
      .catch((err: any) => {
        if (!cancelled) {
          setNodes([]);
          setNodesError(
            err instanceof ApiError ? err.message : err?.message || 'Không tải được nút giao M3'
          );
        }
      })
      .finally(() => {
        if (!cancelled) setNodesLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [city, refreshKey, capOk, nodesOk]);

  // Mỗi trạm có một dòng AADT và một dòng AAWT; chỉ giữ chỉ số đang chọn để không đếm trùng.
  const metricView = useMemo(
    () => stationsForMetric(stations ?? [], filters.metric),
    [stations, filters.metric]
  );
  const metricStations = metricView.features;
  const summary = useMemo(() => vcSummary(metricStations, g), [metricStations, g]);
  const ranked = useMemo(
    () => rankStations(metricStations, g, TOP_BOTTLENECKS),
    [metricStations, g]
  );

  const hiddenNodes = useMemo(
    () =>
      (nodes ?? [])
        .filter((f) => f.properties.nut_co_chai_an !== null)
        .sort(
          (a, b) =>
            (b.properties.y_critical ?? -Infinity) - (a.properties.y_critical ?? -Infinity)
        ),
    [nodes]
  );
  const hiddenCertain = useMemo(
    () => hiddenNodes.filter((f) => f.properties.nut_co_chai_an === 'chac').length,
    [hiddenNodes]
  );

  const cutCounts = useMemo(() => {
    let chiDoan = 0;
    let coNut = 0;
    for (const f of cuts ?? []) {
      if (f.properties.bien_the === 'co_nut') coNut += 1;
      else chiDoan += 1;
    }
    return { chiDoan, coNut };
  }, [cuts]);

  // Lấy cả hai biến thể một lần, chỉ lọc khi vẽ để còn so sánh M2 với M2b.
  const visibleCuts = useMemo(
    () => (cuts ?? []).filter((f) => variant === 'both' || f.properties.bien_the === variant),
    [cuts, variant]
  );

  // Số phần tử *đang vẽ* cho chú giải, tách cạnh/nút và theo biến thể.
  const displayedCuts = useMemo(() => {
    let chiDoan = 0;
    let coNut = 0;
    let coNutNodes = 0;
    for (const f of visibleCuts) {
      if (f.properties.node_id) coNutNodes += 1;
      else if (f.properties.bien_the === 'co_nut') coNut += 1;
      else chiDoan += 1;
    }
    return { chiDoan, coNut, coNutNodes };
  }, [visibleCuts]);

  const overlay = useMemo<MapOverlay>(() => {
    const points: NonNullable<MapOverlay['points']> = [];
    const lines: NonNullable<MapOverlay['lines']> = [];

    for (const f of metricStations) {
      const p = f.properties;
      if (p.lon === null || p.lat === null) continue;
      const vc = vcValues(p, g);
      const selected = selectedId === p.location_id;
      points.push({
        id: p.location_id,
        lat: Number(p.lat),
        lon: Number(p.lon),
        color: vcColor(vc.vcUsed),
        radius: selected ? 9 : 6,
        stroke: selected ? '#0f172a' : '#ffffff',
        weight: selected ? 2.5 : 1.2,
        tooltip: stationTooltip(f, g),
        onClick: () => setSelectedId(p.location_id)
      });
    }

    // LA-4.1: nút cổ chai ẩn (M3) đánh dấu riêng bằng màu tím; 'chắc' tô đặc,
    // 'có thể' chỉ viền để không lẫn với trạm V/C và nút của lát cắt.
    if (showHiddenNodes) {
      for (const f of hiddenNodes) {
        const p = f.properties;
        if (p.lon === null || p.lat === null) continue;
        const certain = p.nut_co_chai_an === 'chac';
        points.push({
          id: `hidden-${p.node_id}`,
          lat: Number(p.lat),
          lon: Number(p.lon),
          color: certain ? '#6d28d9' : '#ede9fe',
          radius: certain ? 9 : 7,
          stroke: certain ? '#ffffff' : '#6d28d9',
          weight: certain ? 3 : 2.5,
          fillOpacity: certain ? 0.95 : 0.9,
          tooltip: nodeTooltip(f)
        });
      }
    }

    // Cạnh của lát cắt tô đậm; nút giao vẽ đè lên trên.
    for (const f of visibleCuts) {
      const p = f.properties;
      if (p.node_id) {
        const pt = geometryPoint(f.geometry);
        if (pt) {
          points.push({
            id: p.cut_id,
            lat: pt[0],
            lon: pt[1],
            color: '#7f1d1d',
            radius: 8,
            stroke: '#ffffff',
            weight: 2.5,
            tooltip: cutTooltip(f)
          });
        }
        continue;
      }
      const color = p.bien_the === 'co_nut' ? '#b91c1c' : '#1d4ed8';
      for (const positions of geometryLines(f.geometry)) {
        lines.push({
          id: p.cut_id,
          positions,
          color,
          weight: p.bien_the === 'co_nut' ? 6 : 4.5,
          opacity: 0.95,
          tooltip: cutTooltip(f)
        });
      }
    }

    return { points, lines };
  }, [metricStations, visibleCuts, hiddenNodes, showHiddenNodes, g, selectedId]);

  const resetSliders = () => {
    setK(K_DEFAULT);
    setG(G_DEFAULT);
    setVariant('co_nut');
  };

  return (
    <ScreenFrame
      code="F8"
      title="Điểm nghẽn tiềm năng"
      description="Đoạn đường và nút giao nào đang gần giới hạn khả năng thông qua? V/C ở trạm, lát cắt nhỏ nhất giữa hai vùng và các trạm cần ưu tiên theo dõi."
      capability={{ health, name: 'bottleneck', label: 'Dữ liệu F8' }}
      actions={
        <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-slate-600">
          {city} · {year}
        </span>
      }
    >
      {!capOk && (
        <CapabilityGate
          health={health}
          name="bottleneck"
          title="Chưa có artifact F8 (bottleneck_stations, bottleneck_cuts)"
        />
      )}

      {capOk && (
        <>
          {/* KPI tóm tắt theo K, g hiện tại */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi
              label={`Trạm V/C ≥ 1`}
              value={fmtInt(summary.overOne)}
              note={`trên ${fmtInt(summary.total)} trạm của ${city} năm ${year}`}
              tone={summary.overOne > 0 ? 'bad' : 'good'}
            />
            <Kpi
              label="Sát giới hạn 0,9–1,0"
              value={fmtInt(summary.nearLimit)}
              note="cần theo dõi trong kỳ quy hoạch tới"
              tone={summary.nearLimit > 0 ? 'warn' : 'neutral'}
            />
            <Kpi
              label="Trạm có nút đèn"
              value={fmtInt(summary.signalised)}
              note="V/C qua nút dùng g (đèn xanh)"
              tone="neutral"
            />
            <Kpi
              label="V/C cao nhất"
              value={fmtVc(summary.maxVc)}
              note={`trung vị ${fmtVc(summary.medianVc)}`}
              tone={(summary.maxVc ?? 0) >= 1 ? 'bad' : 'neutral'}
            />
          </div>

          {/* Thanh trượt K, g và chọn biến thể lát cắt */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-bold text-slate-800">
                <SlidersHorizontal className="h-4 w-4 text-blue-600" />
                <span>Tham số tính V/C</span>
              </div>
              <button
                onClick={resetSliders}
                className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Mặc định (K 10%, g 0,45)
              </button>
            </div>

            <div className="grid gap-5 lg:grid-cols-3">
              <label className="block text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-700">
                    K — tỷ lệ giờ cao điểm
                  </span>
                  <span className="font-mono font-bold text-blue-700">{fmtPct(k)}</span>
                </div>
                <input
                  type="range"
                  min={K_MIN}
                  max={K_MAX}
                  step={0.005}
                  value={k}
                  onChange={(e) => setK(Number(e.target.value))}
                  className="mt-2 h-1.5 w-full cursor-pointer rounded-lg bg-slate-200 accent-blue-600"
                  aria-label="K — tỷ lệ lưu lượng giờ cao điểm"
                />
                <div className="mt-1 flex justify-between text-[10px] text-slate-400">
                  <span>{fmtPct(K_MIN)}</span>
                  <span>peak = K × AADT; gọi lại API</span>
                  <span>{fmtPct(K_MAX)}</span>
                </div>
              </label>

              <label className="block text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-700">
                    g — tỷ lệ đèn xanh mỗi pha
                  </span>
                  <span className="font-mono font-bold text-blue-700">{g.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={G_MIN}
                  max={G_MAX}
                  step={0.01}
                  value={g}
                  onChange={(e) => setG(Number(e.target.value))}
                  className="mt-2 h-1.5 w-full cursor-pointer rounded-lg bg-slate-200 accent-blue-600"
                  aria-label="g — tỷ lệ đèn xanh mỗi pha"
                />
                <div className="mt-1 flex justify-between text-[10px] text-slate-400">
                  <span>{G_MIN.toFixed(2)}</span>
                  <span>V/C nút = peak / (g × khả năng)</span>
                  <span>{G_MAX.toFixed(2)}</span>
                </div>
              </label>

              <label className="block text-xs">
                <span className="font-semibold text-slate-700">Lát cắt hiển thị</span>
                <select
                  value={variant}
                  onChange={(e) => setVariant(e.target.value as Variant)}
                  className="mt-2 w-full rounded-md border border-slate-300 bg-slate-50 px-2.5 py-1.5 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value="co_nut">Có giới hạn nút</option>
                  <option value="chi_doan">Chỉ đoạn</option>
                  <option value="both">Cả hai</option>
                </select>
                <div className="mt-1 text-[10px] text-slate-400">
                  {cutsLoading
                    ? 'đang tải lát cắt…'
                    : `${cutCounts.chiDoan} phần tử chỉ đoạn · ${cutCounts.coNut} phần tử có nút`}
                </div>
              </label>
            </div>
          </div>

          {stationsError && (
            <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-900">
              <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0 text-red-600" />
              <span>{stationsError}</span>
            </div>
          )}

          {cutsError && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0 text-amber-600" />
              <span>Lát cắt: {cutsError}</span>
            </div>
          )}

          {/* Bản đồ: trạm tô theo V/C + cạnh/nút của lát cắt tô đậm */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-800">
                  <Gauge className="h-4 w-4 text-blue-600" />
                  Bản đồ V/C và lát cắt nhỏ nhất
                </h3>
                <p className="text-xs text-slate-500">
                  Trạm trong năm {year}, chỉ số {metricView.metric ?? '—'}; cạnh và nút thuộc lát cắt được tô đậm, không phụ thuộc năm.
                </p>
              </div>
              <span className="text-[11px] text-slate-500">
                {stationsLoading ? 'Đang tải V/C…' : `${fmtInt(metricStations.length)} trạm trên bản đồ`}
              </span>
            </div>

            <MapView
              rows={[]}
              cityMeta={cityMeta}
              overlay={overlay}
              legend={
                <VcLegend
                  chiDoan={displayedCuts.chiDoan}
                  coNut={displayedCuts.coNut}
                  coNutNodes={displayedCuts.coNutNodes}
                  hiddenNodes={showHiddenNodes ? hiddenNodes.length : 0}
                  hiddenNodesCertain={showHiddenNodes ? hiddenCertain : 0}
                />
              }
              minimalControls
              height={500}
            />
          </div>

          {/* LA-4.1: nút cổ chai ẩn (M3) — chỉ hiện khi release có /bottleneck/nodes */}
          {nodesOk && (
            <div className="overflow-hidden rounded-xl border border-violet-200 bg-white shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-violet-100 bg-violet-50/60 px-4 py-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-800">
                    Nút cổ chai ẩn (M3)
                    <span className="ml-2 rounded-full bg-violet-100 px-2 py-0.5 font-mono text-[11px] font-bold text-violet-800">
                      {hiddenNodes.length}
                    </span>
                  </h3>
                  <p className="mt-1 max-w-3xl text-xs leading-relaxed text-slate-500">
                    Nút quá tải Y &gt; 1 − L/C trong khi mọi đoạn dẫn vào đều có V/C &lt; 1. Chỉ nút
                    <strong> chắc</strong> (quá tải cả khi tính bằng q10) mới vào danh sách chính; nút
                    <strong> có thể</strong> chỉ quá tải theo dự báo trung tâm.
                  </p>
                </div>
                <label className="flex cursor-pointer items-center gap-1.5 text-[11px] font-semibold text-slate-600">
                  <input
                    type="checkbox"
                    checked={showHiddenNodes}
                    onChange={(e) => setShowHiddenNodes(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-violet-600 focus:ring-violet-500"
                  />
                  Hiện trên bản đồ
                </label>
              </div>

              {nodesLoading && (
                <p className="px-4 py-4 text-xs text-slate-500">Đang tải nút giao M3…</p>
              )}

              {nodesError && (
                <div className="m-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0 text-amber-600" />
                  <span>Nút giao M3: {nodesError}</span>
                </div>
              )}

              {!nodesLoading && !nodesError && hiddenNodes.length === 0 && (
                <p className="px-4 py-4 text-xs text-slate-500">
                  Release này có <code>nodes.parquet</code> nhưng chưa có nút cổ chai ẩn cho {city}.
                </p>
              )}

              {hiddenNodes.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Nút</th>
                        <th className="px-3 py-2 font-semibold">Loại · pha</th>
                        <th className="px-3 py-2 text-right font-semibold">Y</th>
                        <th className="px-3 py-2 text-right font-semibold">Y(q10)</th>
                        <th className="px-3 py-2 text-right font-semibold">V/C vào lớn nhất</th>
                        <th className="px-3 py-2 font-semibold">Nguồn</th>
                        <th className="px-3 py-2 font-semibold">Mức</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {hiddenNodes.map((f) => {
                        const p = f.properties;
                        const certain = p.nut_co_chai_an === 'chac';
                        return (
                          <tr key={p.node_id} className={certain ? 'bg-violet-50/40' : undefined}>
                            <td className="px-3 py-2 font-mono font-semibold text-slate-900">{p.node_id}</td>
                            <td className="px-3 py-2 text-slate-700">
                              {p.node_type || '—'} · {p.n_pha ?? '—'} pha
                            </td>
                            <td className="px-3 py-2 text-right font-mono font-bold text-slate-800">
                              {fmtVc(p.y_critical)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-slate-600">
                              {fmtVc(p.y_critical_q10)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-slate-600">
                              {fmtVc(p.max_vc_doan_vao)}
                            </td>
                            <td className="px-3 py-2 text-slate-600">{nodeSourceLabel(p.nguon_luu_luong)}</td>
                            <td className="px-3 py-2">
                              <span
                                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                  certain
                                    ? 'bg-violet-100 text-violet-800'
                                    : 'bg-amber-100 text-amber-800'
                                }`}
                              >
                                {hiddenClassLabel(p.nut_co_chai_an)}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              <p className="border-t border-slate-100 px-4 py-2 text-[10px] leading-relaxed text-slate-400">
                Nút không có cờ <code>nut_co_chai_an</code> (không quá tải hoặc không có Y) không nằm trong bảng.
                Nút tím đậm trên bản đồ là nút <strong>chắc</strong>; nút chỉ viền tím là <strong>có thể</strong>.
              </p>
            </div>
          )}

          {/* Bảng 20 điểm nghẽn đầu kèm lý do */}
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
              <div>
                <h3 className="text-sm font-bold text-slate-800">
                  Top {TOP_BOTTLENECKS} điểm nghẽn theo V/C
                </h3>
                <p className="text-xs text-slate-500">
                  Xếp theo V/C dùng (qua nút có đèn nếu có, ngược lại giữa đoạn); K ={' '}
                  {fmtPct(k)}, g = {g.toFixed(2)}.
                </p>
              </div>
              <span className="text-[11px] text-slate-500">
                Hiện {ranked.length}/{fmtInt(metricStations.length)} trạm
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2 font-semibold">#</th>
                    <th className="px-3 py-2 font-semibold">Trạm</th>
                    <th className="px-3 py-2 font-semibold">Loại đường</th>
                    <th className="px-3 py-2 text-right font-semibold">V/C đoạn</th>
                    <th className="px-3 py-2 text-right font-semibold">V/C nút</th>
                    <th className="px-3 py-2 text-right font-semibold">V/C dùng</th>
                    <th className="px-3 py-2 text-right font-semibold">Giờ cao điểm</th>
                    <th className="px-3 py-2 text-right font-semibold">Khả năng</th>
                    <th className="px-3 py-2 font-semibold">Lý do</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {ranked.length === 0 && (
                    <tr>
                      <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                        {stationsLoading
                          ? 'Đang tải dữ liệu V/C…'
                          : `Không có dòng V/C cho ${city} năm ${year}. Thử đổi năm hoặc thành phố.`}
                      </td>
                    </tr>
                  )}
                  {ranked.map(({ feature, rank, vc, reason }) => {
                    const p = feature.properties;
                    const selected = selectedId === p.location_id;
                    return (
                      <tr
                        key={`${p.location_id}|${p.direction}|${p.metric_type}`}
                        onClick={() => setSelectedId(p.location_id)}
                        className={`cursor-pointer transition ${selected ? 'bg-blue-50' : 'hover:bg-slate-50'}`}
                      >
                        <td className="px-3 py-2 font-mono font-bold text-slate-500">{rank}</td>
                        <td className="px-3 py-2">
                          <div className="font-mono font-semibold text-slate-900">{p.location_id}</div>
                          <div className="text-[10px] text-slate-400">
                            {p.direction} · {p.flow_scope}
                          </div>
                        </td>
                        <td className="px-3 py-2 text-slate-700">
                          {osmTypeLabel(p.osm_type)}
                          {p.lanes_imputed ? (
                            <span className="ml-1 text-[10px] text-amber-600" title="số làn suy theo loại đường">
                              †
                            </span>
                          ) : null}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-700">{fmtVc(vc.vcDoan)}</td>
                        <td className="px-3 py-2 text-right font-mono text-slate-700">{fmtVc(vc.vcCoDen)}</td>
                        <td
                          className="px-3 py-2 text-right font-mono font-bold"
                          style={{ color: vcColor(vc.vcUsed) }}
                        >
                          {fmtVc(vc.vcUsed)}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-600">
                          {fmtInt(p.peak_vph)}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-600">
                          {fmtInt(p.capacity_vph)}
                        </td>
                        <td className="max-w-[16rem] px-3 py-2 text-slate-600">{reason}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Một dòng ghi chú giới hạn (7.3) */}
          <p className="flex items-start gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-[11px] leading-relaxed text-slate-500">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-amber-500" />
            Giới hạn: K và g là giả định (chưa có chu kỳ đèn thật); V/C suy từ AADT và chỉ xét trạm có máy đếm,
            cạnh chưa có máy chưa được đối chiếu;{' '}
            {nodesOk
              ? 'nút cổ chai ẩn lấy từ nodes.parquet (M3), chỉ hiện khi release có artifact.'
              : 'nút cổ chai ẩn chưa có trong release này (thiếu nodes.parquet).'}
          </p>
        </>
      )}
    </ScreenFrame>
  );
};

const Kpi: React.FC<{
  label: string;
  value: string;
  note: string;
  tone: 'good' | 'bad' | 'warn' | 'neutral';
}> = ({ label, value, note, tone }) => {
  const bar: Record<string, string> = {
    good: 'bg-emerald-500',
    bad: 'bg-rose-500',
    warn: 'bg-amber-500',
    neutral: 'bg-slate-300'
  };
  return (
    <article className="relative overflow-hidden rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <span className={`absolute inset-x-0 top-0 h-[3px] ${bar[tone]}`} />
      <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">{label}</div>
      <div className="mt-1.5 font-mono text-2xl font-semibold leading-none text-slate-900 tabular-nums">
        {value}
      </div>
      <div className="mt-1.5 text-xs leading-snug text-slate-400">{note}</div>
    </article>
  );
};
