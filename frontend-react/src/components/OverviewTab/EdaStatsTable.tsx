import React from 'react';
import { EdaItem } from '../../types';
import { fmt, pct } from '../../utils/formatters';
import { Table, AlertCircle } from 'lucide-react';

interface EdaStatsTableProps {
  eda: EdaItem[] | null;
  note?: [string, string] | null;
  loading?: boolean;
}

export const EdaStatsTable: React.FC<EdaStatsTableProps> = ({ eda, note, loading }) => {
  return (
    <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-4">
      <div className="flex items-center space-x-2">
        <Table className="w-4 h-4 text-blue-600" />
        <h3 className="text-sm font-bold text-slate-800">
          Thống kê EDA theo osm_type (Team 2)
        </h3>
      </div>

      {loading && !eda && !note ? (
        <div className="text-xs text-slate-400 italic py-4 text-center">Đang tải…</div>
      ) : note ? (
        <div className="bg-blue-50 border border-blue-200 text-blue-800 p-3 rounded-lg text-xs flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 text-blue-600 flex-shrink-0" />
          <span>
            EDA chưa khả dụng: <strong>{note[0]}</strong> – {note[1]}
          </span>
        </div>
      ) : eda && eda.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <th className="py-2.5 px-3 font-semibold">osm_type</th>
                <th className="py-2.5 px-3 font-semibold">flow_scope</th>
                <th className="py-2.5 px-3 font-semibold text-right">n</th>
                <th className="py-2.5 px-3 font-semibold text-right">IQR</th>
                <th className="py-2.5 px-3 font-semibold text-right">median</th>
                <th className="py-2.5 px-3 font-semibold text-right">mean</th>
                <th className="py-2.5 px-3 font-semibold text-right">p10</th>
                <th className="py-2.5 px-3 font-semibold text-right">p90</th>
                <th className="py-2.5 px-3 font-semibold text-right">missing_rate (lanes)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {eda.map((item, idx) => (
                <tr key={`${item.flow_scope ?? ''}|${item.osm_type ?? ''}|${idx}`} className="hover:bg-slate-50">
                  <td className="py-2 px-3 font-semibold text-slate-900">{item.osm_type}</td>
                  <td className="py-2 px-3 text-slate-500">{item.flow_scope ?? '—'}</td>
                  <td className="py-2 px-3 text-right">{fmt(item.n_locations ?? item.n)}</td>
                  <td className="py-2 px-3 text-right">{fmt(item.iqr)}</td>
                  <td className="py-2 px-3 text-right font-medium text-blue-600">{fmt(item.median)}</td>
                  <td className="py-2 px-3 text-right">{fmt(item.mean)}</td>
                  <td className="py-2 px-3 text-right">{fmt(item.p10)}</td>
                  <td className="py-2 px-3 text-right">{fmt(item.p90)}</td>
                  <td className="py-2 px-3 text-right">{pct(item.missing_lanes_rate ?? item.missing_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="text-xs text-slate-400 italic py-4 text-center">
          Không có dữ liệu thống kê EDA cho bộ lọc này.
        </div>
      )}
    </div>
  );
};
