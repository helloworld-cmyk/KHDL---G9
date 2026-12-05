import React, { useState } from 'react';
import { CityMeta, FilterState, HealthResponse } from '../types';
import { FLOW_SCOPES, PIPELINE_STATUS_TEXT } from '../config';
import { capabilityOk, dataFingerprint, defaultMetric } from '../utils/formatters';
import { fmtVn } from '../utils/timeutil';
import {
  Filter,
  Layers,
  Clock,
  RotateCcw,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  Sliders,
  CheckSquare,
  Square
} from 'lucide-react';

interface SidebarProps {
  cities: CityMeta[];
  health: HealthResponse | null;
  filters: FilterState;
  onChangeFilters: (f: FilterState) => void;
  onResetFilters: (city: string | null) => void;
  onRefreshData: (city: string | null) => void;
  isLoading: boolean;
}

const ALL_FLOW = '(tất cả)';

export const Sidebar: React.FC<SidebarProps> = ({
  cities,
  health,
  filters,
  onChangeFilters,
  onResetFilters,
  onRefreshData,
  isLoading
}) => {
  const [isNewDataExpanded, setIsNewDataExpanded] = useState(true);

  const currentCityMeta = cities.find((c) => c.city === filters.city) || cities[0];
  const caps = health?.capabilities || {};

  const spatialOk = capabilityOk(caps, 'spatial');
  const graphOk = capabilityOk(caps, 'graph');
  const networkOk = capabilityOk(caps, 'network_aadt', false);

  // Years with data for the current city (newest first); the full range only when /cities has no list
  const years: number[] = [];
  if (currentCityMeta?.years?.length) {
    years.push(...[...currentCityMeta.years].sort((a, b) => b - a));
  } else if (currentCityMeta) {
    for (let y = currentCityMeta.year_max; y >= currentCityMeta.year_min; y--) {
      years.push(y);
    }
  }

  // Handle city change -> resets invalid year/metric
  const handleCityChange = (newCity: string) => {
    const meta = cities.find((c) => c.city === newCity);
    if (!meta) return;
    const newYear = meta.year_max;
    const newMetric = defaultMetric(meta.metric_types);
    onChangeFilters({
      ...filters,
      city: newCity,
      year: newYear,
      metric: newMetric
    });
  };

  // Group new_data by city
  const newDataByCity: Record<string, { year: number; layer1_rows?: number }[]> = {};
  if (health?.new_data) {
    for (const item of health.new_data) {
      if (!newDataByCity[item.city]) newDataByCity[item.city] = [];
      newDataByCity[item.city].push(item);
    }
  }

  const cityCount = Object.keys(newDataByCity).length;
  const fp = dataFingerprint(health);

  return (
    <aside className="w-full lg:w-72 bg-white border-r border-slate-200 p-4 flex flex-col space-y-6 text-sm flex-shrink-0">
      {/* Filter Section */}
      <div>
        <div className="flex items-center space-x-2 text-slate-800 font-bold mb-3 pb-2 border-b border-slate-100">
          <Filter className="w-4 h-4 text-blue-600" />
          <span>Bộ lọc dữ liệu</span>
        </div>

        <div className="space-y-3.5">
          {/* City */}
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">City</label>
            <select
              value={filters.city}
              onChange={(e) => handleCityChange(e.target.value)}
              className="w-full bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 font-medium"
            >
              {cities.map((c) => (
                <option key={c.city} value={c.city}>
                  {c.city} ({c.country || 'N/A'})
                </option>
              ))}
            </select>
          </div>

          {/* Year */}
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Year</label>
            <select
              value={filters.year}
              onChange={(e) => onChangeFilters({ ...filters, year: Number(e.target.value) })}
              className="w-full bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 font-medium"
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {y} {y === currentCityMeta?.year_max ? '(Mới nhất)' : ''}
                </option>
              ))}
            </select>
          </div>

          {/* Metric Type */}
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">metric_type</label>
            <select
              value={filters.metric}
              onChange={(e) => onChangeFilters({ ...filters, metric: e.target.value })}
              className="w-full bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 font-medium"
            >
              {currentCityMeta?.metric_types.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          {/* Flow Scope */}
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">flow_scope</label>
            <select
              value={filters.flow || ALL_FLOW}
              onChange={(e) =>
                onChangeFilters({
                  ...filters,
                  flow: e.target.value === ALL_FLOW ? null : e.target.value
                })
              }
              className="w-full bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 font-medium"
            >
              <option value={ALL_FLOW}>{ALL_FLOW}</option>
              {FLOW_SCOPES.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </div>

          {/* ML Label Only */}
          <div className="pt-1">
            <label className="flex items-center space-x-2 text-xs font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={filters.ml_only}
                onChange={(e) => onChangeFilters({ ...filters, ml_only: e.target.checked })}
                className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-3.5 w-3.5"
              />
              <span>ml_label_ok only</span>
            </label>
          </div>
        </div>
      </div>

      {/* Map Layers Section */}
      <div>
        <div className="flex items-center space-x-2 text-slate-800 font-bold mb-3 pb-2 border-b border-slate-100">
          <Layers className="w-4 h-4 text-blue-600" />
          <span>Layer bản đồ</span>
        </div>

        <div className="space-y-2.5 text-xs">
          <label className="flex items-center space-x-2 text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={filters.show_points}
              onChange={(e) => onChangeFilters({ ...filters, show_points: e.target.checked })}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-3.5 w-3.5"
            />
            <span className="font-medium">Traffic points</span>
          </label>

          <label
            className={`flex items-center space-x-2 ${networkOk ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'
              }`}
            title={networkOk ? 'F1: dự báo AADT cho mọi cạnh của mạng drive' : 'capability network_aadt: unavailable'}
          >
            <input
              type="checkbox"
              checked={filters.show_network && networkOk}
              disabled={!networkOk}
              onChange={(e) => onChangeFilters({ ...filters, show_network: e.target.checked })}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-3.5 w-3.5"
            />
            <span className="font-medium">
              AADT toàn mạng <span className="font-mono text-[10px] text-slate-400">F1</span>
            </span>
          </label>

          <label
            className={`flex items-center space-x-2 ${spatialOk ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'
              }`}
            title={spatialOk ? undefined : 'capability spatial: unavailable'}
          >
            <input
              type="checkbox"
              checked={filters.show_cluster && spatialOk}
              disabled={!spatialOk}
              onChange={(e) => onChangeFilters({ ...filters, show_cluster: e.target.checked })}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-3.5 w-3.5"
            />
            <span>Cluster (Team 5)</span>
          </label>

          <label
            className={`flex items-center space-x-2 ${spatialOk ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'
              }`}
            title={spatialOk ? undefined : 'capability spatial: unavailable'}
          >
            <input
              type="checkbox"
              checked={filters.show_lisa && spatialOk}
              disabled={!spatialOk}
              onChange={(e) => onChangeFilters({ ...filters, show_lisa: e.target.checked })}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-3.5 w-3.5"
            />
            <span>LISA (Team 5)</span>
          </label>

          <label
            className={`flex items-center space-x-2 ${graphOk ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'
              }`}
            title={graphOk ? undefined : 'capability graph: unavailable'}
          >
            <input
              type="checkbox"
              checked={filters.show_graph && graphOk}
              disabled={!graphOk}
              onChange={(e) => onChangeFilters({ ...filters, show_graph: e.target.checked })}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-3.5 w-3.5"
            />
            <span>Graph centrality (Team 4)</span>
          </label>
        </div>

        {/* Limit Slider */}
        <div className="mt-4 pt-3 border-t border-slate-100">
          <div className="flex justify-between items-center text-xs font-semibold text-slate-600 mb-1">
            <span>Giới hạn số điểm</span>
            <span className="text-blue-600">{filters.limit.toLocaleString()}</span>
          </div>
          <input
            type="range"
            min="500"
            max="5000"
            step="500"
            value={filters.limit}
            onChange={(e) => onChangeFilters({ ...filters, limit: Number(e.target.value) })}
            className="w-full accent-blue-600 h-1.5 bg-slate-200 rounded-lg cursor-pointer"
          />
          <div className="flex justify-between text-[10px] text-slate-400 mt-0.5">
            <span>500</span>
            <span>Tối đa 5,000</span>
          </div>
        </div>

        {/* Reset Filter Button */}
        <button
          onClick={(e) => onResetFilters(null)}
          className="mt-4 w-full flex items-center justify-center space-x-1.5 text-xs text-slate-600 bg-slate-100 hover:bg-slate-200 py-1.5 px-3 rounded-md transition font-medium"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Reset bộ lọc</span>
        </button>
      </div>

      {/* Freshness Section */}
      <div className="bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs space-y-2">
        <div className="flex items-center space-x-1.5 font-bold text-slate-800">
          <Clock className="w-3.5 h-3.5 text-blue-600" />
          <span>Độ mới dữ liệu</span>
        </div>

        <div className="space-y-1 text-slate-600 text-[11px]">
          <div>
            Cập nhật lần cuối:{' '}
            <strong className="text-slate-800">{fmtVn(health?.last_updated)}</strong>
          </div>
          <div>
            Lần chạy pipeline:{' '}
            <strong className="text-slate-800">
              {health?.pipeline_status
                ? PIPELINE_STATUS_TEXT[health.pipeline_status] || health.pipeline_status
                : 'Chưa có thông tin'}
            </strong>
          </div>
          {fp && (
            <div>
              Phiên bản: <code className="bg-slate-200 px-1 py-0.5 rounded text-slate-900">{fp}</code>
            </div>
          )}
        </div>

        {/* New Data Accordion */}
        {cityCount > 0 ? (
          <div className="mt-2 border-t border-slate-200 pt-2">
            <button
              onClick={() => setIsNewDataExpanded(!isNewDataExpanded)}
              className="flex justify-between items-center w-full text-left font-semibold text-[11px] text-blue-700 hover:text-blue-800"
            >
              <span>Dữ liệu vừa thêm ({cityCount} TP)</span>
              {isNewDataExpanded ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
            </button>

            {isNewDataExpanded && (
              <div className="mt-1.5 space-y-1 max-h-36 overflow-y-auto pr-1 text-[11px] text-slate-600">
                {Object.entries(newDataByCity)
                  .sort(([a], [b]) => a.localeCompare(b))
                  .map(([c, items]) => (
                    <div key={c} className="bg-white p-1.5 rounded border border-slate-200">
                      <span className="font-bold text-slate-800">{c}</span>
                      <div className="text-[10px] text-slate-500">
                        {items
                          .sort((x, y) => x.year - y.year)
                          .map(
                            (it) =>
                              `${it.year}${(it.layer1_rows !== undefined && it.layer1_rows !== null)
                                ? ` (${it.layer1_rows.toLocaleString()} dòng)`
                                : ''
                              }`
                          )
                          .join(' · ')}
                      </div>
                    </div>
                  ))}
              </div>
            )}
          </div>
        ) : (
          <div className="text-[10px] text-slate-400 italic pt-1 border-t border-slate-200">
            Lần cập nhật gần nhất không thêm dữ liệu mới.
          </div>
        )}

        <button
          onClick={(e) => onRefreshData(filters.city)}
          disabled={isLoading}
          className="mt-2 w-full flex items-center justify-center space-x-1.5 text-xs text-blue-700 bg-blue-50 hover:bg-blue-100 py-1 px-2 rounded transition font-medium border border-blue-200"
        >
          <RefreshCw className={`w-3 h-3 ${isLoading ? 'animate-spin' : ''}`} />
          <span>Làm mới dữ liệu</span>
        </button>
      </div>
    </aside>
  );
};
