import React, { useState, useMemo } from 'react';
import { TemporalItem, FilterState } from '../../types';
import { fmt } from '../../utils/formatters';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from 'recharts';
import { TrendingUp, AlertCircle } from 'lucide-react';

interface TemporalTrendsProps {
  temporal: TemporalItem[] | null;
  note?: [string, string] | null;
  filters: FilterState;
  loading?: boolean;
}

export const TemporalTrends: React.FC<TemporalTrendsProps> = ({ temporal, note, filters, loading }) => {
  // Find all numeric columns in temporal data
  const numericColumns = useMemo(() => {
    if (!temporal || temporal.length === 0) return [];
    const first = temporal[0];
    // per-year columns only: the slope is one number for the whole series
    return Object.keys(first).filter(
      (k) => k !== 'year' && k !== 'theil_sen_slope' && typeof first[k] === 'number'
    );
  }, [temporal]);

  const [selectedMetric, setSelectedMetric] = useState<string>('median_value');

  const activeMetric = numericColumns.includes(selectedMetric)
    ? selectedMetric
    : numericColumns[0] || 'median_value';

  return (
    <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center space-x-2">
          <TrendingUp className="w-4 h-4 text-blue-600" />
          <h3 className="text-sm font-bold text-slate-800">
            Xu hướng theo năm (Team 3)
          </h3>
        </div>

        {numericColumns.length > 0 && (
          <div className="flex items-center space-x-2 text-xs">
            <span className="text-slate-500 font-medium">Chỉ số hiển thị:</span>
            <select
              value={activeMetric}
              onChange={(e) => setSelectedMetric(e.target.value)}
              className="bg-slate-50 border border-slate-300 rounded px-2.5 py-1 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              {numericColumns.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {loading && !temporal && !note ? (
        <div className="text-xs text-slate-400 italic py-4 text-center">Đang tải…</div>
      ) : note ? (
        <div className="bg-blue-50 border border-blue-200 text-blue-800 p-3 rounded-lg text-xs flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 text-blue-600 flex-shrink-0" />
          <span>
            Temporal chưa khả dụng: <strong>{note[0]}</strong> – {note[1]}
          </span>
        </div>
      ) : temporal && temporal.length > 0 ? (
        <div className="space-y-4">
          {/* Trend Line Chart */}
          <div className="h-64 w-full pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={temporal} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="year" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      const d = payload[0].payload as TemporalItem;
                      return (
                        <div className="bg-slate-900 text-white text-xs p-2.5 rounded shadow-lg">
                          <div className="font-semibold text-blue-300">Năm {d.year}</div>
                          <div>{activeMetric}: {fmt(d[activeMetric])}</div>
                          {d.n_locations !== undefined && (
                            <div className="text-slate-400">Locations: {d.n_locations}</div>
                          )}
                          {d.trend && <div className="text-slate-400">Trend: {d.trend}</div>}
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Line
                  type="monotone"
                  dataKey={activeMetric}
                  stroke="#2563eb"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: '#2563eb' }}
                  activeDot={{ r: 6 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Temporal Data Table */}
          <div className="overflow-x-auto max-h-48 border border-slate-200 rounded-lg">
            <table className="w-full text-xs text-left border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                <tr>
                  <th className="py-2 px-3 font-semibold">Năm</th>
                  <th className="py-2 px-3 font-semibold text-right">Locations</th>
                  <th className="py-2 px-3 font-semibold text-right">Median {filters.metric}</th>
                  <th className="py-2 px-3 font-semibold text-right">Base Year Index</th>
                  <th className="py-2 px-3 font-semibold text-right">Theil-Sen Slope</th>
                  <th className="py-2 px-3 font-semibold">Quality Flag</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {temporal.map((row) => (
                  <tr key={row.year} className="hover:bg-slate-50">
                    <td className="py-1.5 px-3 font-bold text-slate-900">{row.year}</td>
                    <td className="py-1.5 px-3 text-right">{fmt(row.n_locations)}</td>
                    <td className="py-1.5 px-3 text-right font-semibold text-blue-600">
                      {fmt(row.median_value)}
                    </td>
                    <td className="py-1.5 px-3 text-right">{fmt(row.base_year_index)}</td>
                    <td className="py-1.5 px-3 text-right">{fmt(row.theil_sen_slope)}</td>
                    <td className="py-1.5 px-3 text-slate-500">
                      {row.quality_flag ? (
                        <span className="bg-amber-100 text-amber-800 text-[10px] px-1.5 py-0.5 rounded">
                          {row.quality_flag}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="text-xs text-slate-400 italic py-4 text-center">
          Không có chuỗi temporal cho bộ lọc này ({filters.city} - {filters.metric}).
        </div>
      )}
    </div>
  );
};
