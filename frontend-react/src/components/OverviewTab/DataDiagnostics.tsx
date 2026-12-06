import React, { useState, useMemo } from 'react';
import { TrafficRow, FilterState } from '../../types';
import { API_URL } from '../../config';
import { ChevronDown, ChevronUp, Terminal } from 'lucide-react';

interface DataDiagnosticsProps {
  rows: TrafficRow[];
  filters: FilterState;
  useMock: boolean;
}

export const DataDiagnostics: React.FC<DataDiagnosticsProps> = ({ rows, filters, useMock }) => {
  const [isOpen, setIsOpen] = useState(false);

  const stats = useMemo(() => {
    if (rows.length === 0) return null;

    const values = rows.map((r) => (r.value === null || r.value === undefined ? NaN : Number(r.value)));
    const nullOrNan = values.filter((v) => Number.isNaN(v)).length;
    const lteZero = values.filter((v) => !Number.isNaN(v) && v <= 0).length;
    const gtZero = values.filter((v) => !Number.isNaN(v) && v > 0).length;

    // Check nulls per column
    const sample = rows[0];
    const columns = Object.keys(sample);
    const colStats = columns.map((col) => {
      let nullCount = 0;
      for (const r of rows) {
        if (r[col] === null || r[col] === undefined) nullCount++;
      }
      return {
        col,
        dtype: typeof sample[col],
        nulls: nullCount,
        sample: String(sample[col] ?? 'null')
      };
    });

    return { nullOrNan, lteZero, gtZero, colStats, firstRaw: sample };
  }, [rows]);

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between p-4 bg-slate-50 hover:bg-slate-100 transition text-left"
      >
        <div className="flex items-center space-x-2">
          <Terminal className="w-4 h-4 text-slate-600" />
          <span className="font-bold text-sm text-slate-800">
            Chẩn đoán dữ liệu (dùng khi biểu đồ trống)
          </span>
        </div>
        {isOpen ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
      </button>

      {isOpen && (
        <div className="p-4 space-y-4 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-slate-50 p-3 rounded-lg border border-slate-200">
            <div>
              <div className="text-slate-500">Số bản ghi nhận từ API:</div>
              <div className="text-base font-bold text-slate-900">{rows.length.toLocaleString()}</div>
            </div>
            <div>
              <div className="text-slate-500">Nguồn dữ liệu:</div>
              <div className="font-mono font-bold text-blue-600">{useMock ? 'MOCK DATA' : API_URL}</div>
            </div>
          </div>

          <div>
            <div className="font-semibold text-slate-700 mb-1">Tham số gửi lên:</div>
            <pre className="bg-slate-900 text-slate-100 p-2.5 rounded text-[11px] overflow-x-auto">
              {JSON.stringify(
                {
                  city: filters.city,
                  year: filters.year,
                  metric_type: filters.metric,
                  flow_scope: filters.flow,
                  ml_only: filters.ml_only,
                  limit: filters.limit
                },
                null,
                2
              )}
            </pre>
          </div>

          {stats && (
            <>
              <div>
                <div className="font-semibold text-slate-700 mb-1">Thống kê trường `value`:</div>
                <div className="bg-slate-100 p-2.5 rounded text-slate-700 space-x-4">
                  <span>
                    null/không phải số = <strong>{stats.nullOrNan}</strong>
                  </span>
                  <span>
                    ≤ 0 = <strong>{stats.lteZero}</strong>
                  </span>
                  <span>
                    &gt; 0 = <strong className="text-emerald-600">{stats.gtZero}</strong>
                  </span>
                </div>
              </div>

              <div>
                <div className="font-semibold text-slate-700 mb-1">Kiểu dữ liệu và số giá trị null mỗi cột:</div>
                <div className="overflow-x-auto border border-slate-200 rounded max-h-48">
                  <table className="w-full text-[11px] text-left border-collapse">
                    <thead className="bg-slate-100 text-slate-600 sticky top-0">
                      <tr>
                        <th className="py-1 px-2.5">Cột</th>
                        <th className="py-1 px-2.5">Kiểu</th>
                        <th className="py-1 px-2.5 text-right">Số null</th>
                        <th className="py-1 px-2.5">Mẫu</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-slate-700">
                      {stats.colStats.map((c) => (
                        <tr key={c.col}>
                          <td className="py-1 px-2.5 font-mono text-slate-900">{c.col}</td>
                          <td className="py-1 px-2.5 text-slate-500">{c.dtype}</td>
                          <td className="py-1 px-2.5 text-right font-semibold text-rose-600">{c.nulls}</td>
                          <td className="py-1 px-2.5 text-slate-600 truncate max-w-xs">{c.sample}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div>
                <div className="font-semibold text-slate-700 mb-1">Bản ghi thô đầu tiên từ API:</div>
                <pre className="bg-slate-900 text-emerald-400 p-2.5 rounded text-[11px] max-h-48 overflow-y-auto">
                  {JSON.stringify(stats.firstRaw, null, 2)}
                </pre>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};
