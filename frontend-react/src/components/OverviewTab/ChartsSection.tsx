import React, { useMemo } from 'react';
import { TrafficRow, FilterState } from '../../types';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell
} from 'recharts';

interface ChartsSectionProps {
  rows: TrafficRow[];
  filters: FilterState;
}

export const ChartsSection: React.FC<ChartsSectionProps> = ({ rows, filters }) => {
  // 1. Histogram on log10(AADT)
  const { histData, droppedCount, histTicks } = useMemo(() => {
    const positiveValues = rows
      .map((r) => Number(r.value))
      .filter((v) => !Number.isNaN(v) && v > 0);
    const dropped = rows.length - positiveValues.length;

    if (positiveValues.length === 0) {
      return { histData: [], droppedCount: dropped, histTicks: [] };
    }

    const logValues = positiveValues.map((v) => Math.log10(v));
    const minLog = Math.floor(Math.min(...logValues));
    const maxLog = Math.ceil(Math.max(...logValues));
    const binCount = 35;
    const binWidth = (maxLog - minLog) / binCount;

    const bins = new Array(binCount).fill(0);
    for (const lv of logValues) {
      let bIdx = Math.floor((lv - minLog) / binWidth);
      if (bIdx >= binCount) bIdx = binCount - 1;
      if (bIdx < 0) bIdx = 0;
      bins[bIdx]++;
    }

    const data = bins.map((count, i) => {
      const midLog = minLog + (i + 0.5) * binWidth;
      const actualVal = Math.round(Math.pow(10, midLog));
      return {
        bin: actualVal.toLocaleString(),
        logVal: Number(midLog.toFixed(2)),
        count,
        label: `~${actualVal.toLocaleString()} xe/ngày`
      };
    });

    const ticks: number[] = [];
    for (let t = minLog; t <= maxLog; t++) {
      ticks.push(t);
    }

    return { histData: data, droppedCount: dropped, histTicks: ticks };
  }, [rows]);

  // 2. AADT by osm_type (Aggregated median & range)
  const NO_OSM_MATCH = 'chưa ghép OSM';
  const osmData = useMemo(() => {
    const groups: Record<string, number[]> = {};
    for (const r of rows) {
      // Stations without an OSM match have osm_type null; group them under one label.
      const key = r.osm_type ?? NO_OSM_MATCH;
      if (!groups[key]) groups[key] = [];
      const val = Number(r.value);
      if (!Number.isNaN(val) && val > 0) {
        groups[key].push(val);
      }
    }

    return Object.entries(groups).map(([osm, vals]) => {
      vals.sort((a, b) => a - b);
      const n = vals.length;
      const median = n > 0 ? vals[Math.floor(n / 2)] : 0;
      const mean = n > 0 ? Math.round(vals.reduce((a, b) => a + b, 0) / n) : 0;
      return {
        osm_type: osm,
        count: n,
        median,
        mean
      };
    });
  }, [rows]);

  // 3. Breakdown by data_kind
  const dataKindBreakdown = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of rows) {
      counts[r.data_kind] = (counts[r.data_kind] || 0) + 1;
    }
    return Object.entries(counts).map(([name, count]) => ({ name, count }));
  }, [rows]);

  // 4. Breakdown by flow_scope
  const flowScopeBreakdown = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of rows) {
      counts[r.flow_scope] = (counts[r.flow_scope] || 0) + 1;
    }
    return Object.entries(counts).map(([name, count]) => ({ name, count }));
  }, [rows]);

  // 5. Quality flags breakdown
  const qualityFlagsBreakdown = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of rows) {
      const flags = Array.isArray(r.quality_flags) ? r.quality_flags : [];
      if (flags.length === 0) {
        counts['none'] = (counts['none'] || 0) + 1;
      } else {
        for (const f of flags) {
          const key = f || 'none';
          counts[key] = (counts[key] || 0) + 1;
        }
      }
    }
    return Object.entries(counts).map(([name, count]) => ({ name, count }));
  }, [rows]);

  const titlePrefix = `${filters.city} ${filters.year} ${filters.metric}`;

  return (
    <div className="space-y-6">
      <div className="text-xs text-slate-500 font-medium">
        {filters.city} | {filters.year} | {filters.metric} | {filters.flow || 'all flow_scope'} | Đơn vị: vehicles/day
      </div>

      {/* Row 1: Histogram & Osm Type */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Histogram */}
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <h3 className="text-sm font-bold text-slate-800 mb-1">
            Phân phối {filters.metric} (thang log10) · {titlePrefix}
          </h3>
          <p className="text-[11px] text-slate-400 mb-3">Tự chia bin trên log10({filters.metric}), trục X hiển thị giá trị xe/ngày</p>

          {histData.length > 0 ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={histData} margin={{ top: 10, right: 10, left: 0, bottom: 25 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                  <XAxis
                    dataKey="bin"
                    tick={{ fontSize: 10, fill: '#64748b' }}
                    interval={Math.floor(histData.length / 6)}
                    angle={-20}
                    textAnchor="end"
                  />
                  <YAxis tick={{ fontSize: 10, fill: '#64748b' }} allowDecimals={false} />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (active && payload && payload.length) {
                        const d = payload[0].payload;
                        return (
                          <div className="bg-slate-900 text-white text-xs p-2 rounded shadow-lg">
                            <div className="font-semibold">{d.label}</div>
                            <div>Số bản ghi: {d.count.toLocaleString()}</div>
                          </div>
                        );
                      }
                      return null;
                    }}
                  />
                  <Bar dataKey="count" fill="#1f77b4" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-slate-400 italic">
              Không có giá trị {filters.metric} dương để vẽ phân phối.
            </div>
          )}

          {droppedCount > 0 && (
            <div className="text-[10px] text-slate-400 mt-2">
              Bỏ qua {droppedCount} bản ghi có {filters.metric} thiếu hoặc ≤ 0 (không vẽ được trên trục log).
            </div>
          )}
        </div>

        {/* Osm Type Distribution */}
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <h3 className="text-sm font-bold text-slate-800 mb-1">
            {filters.metric} theo osm_type · {titlePrefix}
          </h3>
          <p className="text-[11px] text-slate-400 mb-3">Giá trị {filters.metric} trung vị (Median) theo từng loại đường</p>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={osmData} margin={{ top: 10, right: 10, left: 10, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="osm_type" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} />
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      const d = payload[0].payload;
                      return (
                        <div className="bg-slate-900 text-white text-xs p-2.5 rounded shadow-lg">
                          <div className="font-semibold text-blue-300">{d.osm_type}</div>
                          <div>Median {filters.metric}: {d.median.toLocaleString()} xe/ngày</div>
                          <div>Mean {filters.metric}: {d.mean.toLocaleString()} xe/ngày</div>
                          <div>Số bản ghi: {d.count.toLocaleString()}</div>
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Bar dataKey="median" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 2: Breakdown Data Kind & Flow Scope */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <h3 className="text-sm font-bold text-slate-800 mb-2">Breakdown data_kind</h3>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dataKindBreakdown} margin={{ top: 10, right: 10, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#06b6d4" radius={[4, 4, 0, 0]}>
                  {dataKindBreakdown.map((_, i) => (
                    <Cell key={i} fill={['#0284c7', '#0d9488', '#f59e0b'][i % 3]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <h3 className="text-sm font-bold text-slate-800 mb-2">Breakdown flow_scope</h3>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={flowScopeBreakdown} margin={{ top: 10, right: 10, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#8b5cf6" radius={[4, 4, 0, 0]}>
                  {flowScopeBreakdown.map((_, i) => (
                    <Cell key={i} fill={['#6366f1', '#8b5cf6', '#ec4899', '#64748b'][i % 4]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 3: Quality Flags */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
        <h3 className="text-sm font-bold text-slate-800 mb-2">Quality flags</h3>
        <div className="h-48 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={qualityFlagsBreakdown} margin={{ top: 10, right: 10, left: 0, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748b' }} />
              <YAxis tick={{ fontSize: 10, fill: '#64748b' }} allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" fill="#f43f5e" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
};
