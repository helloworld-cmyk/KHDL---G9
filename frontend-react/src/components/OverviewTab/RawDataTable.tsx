import React, { useState, useMemo } from 'react';
import { TrafficRow } from '../../types';
import { fmt } from '../../utils/formatters';
import { ChevronDown, ChevronUp, Download, Search } from 'lucide-react';

/** Rows whose id, road type, data kind or flow scope contain the term; null fields never match. */
export function searchRows(rows: TrafficRow[], searchTerm: string): TrafficRow[] {
  const term = searchTerm.trim().toLowerCase();
  if (!term) return rows;
  return rows.filter((r) =>
    [r.location_id, r.osm_type, r.data_kind, r.flow_scope].some((field) =>
      String(field ?? '').toLowerCase().includes(term)
    )
  );
}

interface RawDataTableProps {
  rows: TrafficRow[];
}

export const RawDataTable: React.FC<RawDataTableProps> = ({ rows }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const filteredRows = useMemo(() => searchRows(rows, searchTerm), [rows, searchTerm]);

  const totalPages = Math.ceil(filteredRows.length / pageSize) || 1;
  const currentRows = filteredRows.slice((page - 1) * pageSize, page * pageSize);

  const handleExportCsv = () => {
    if (rows.length === 0) return;
    const headers = [
      'location_id',
      'city',
      'year',
      'metric_type',
      'value',
      'unit',
      'osm_type',
      'osm_lanes',
      'osm_maxspeed',
      'flow_scope',
      'data_kind',
      'ml_label_ok',
      'osm_match_status',
      'quality_flags',
      'lon',
      'lat'
    ];
    const csvLines = [headers.join(',')];
    for (const r of rows) {
      const flags = Array.isArray(r.quality_flags) ? r.quality_flags.join(';') : r.quality_flags || '';
      const line = [
        r.location_id,
        r.city,
        r.year,
        r.metric_type,
        r.value,
        r.unit || 'vehicles_per_day',
        r.osm_type,
        r.osm_lanes ?? '',
        r.osm_maxspeed ?? '',
        r.flow_scope,
        r.data_kind,
        r.ml_label_ok,
        r.osm_match_status ?? '',
        `"${flags}"`,
        r.lon,
        r.lat
      ];
      csvLines.push(line.join(','));
    }
    const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `traffic_${rows[0]?.city || 'data'}_${rows[0]?.year || ''}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between p-4 bg-slate-50 hover:bg-slate-100 transition text-left"
      >
        <span className="font-bold text-sm text-slate-800">
          Bảng dữ liệu ({rows.length.toLocaleString()} bản ghi)
        </span>
        {isOpen ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
      </button>

      {isOpen && (
        <div className="p-4 space-y-3">
          <div className="flex flex-col sm:flex-row justify-between items-center gap-3">
            <div className="relative w-full sm:w-64">
              <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-slate-400" />
              <input
                type="text"
                placeholder="Tìm location_id, osm, data_kind..."
                value={searchTerm}
                onChange={(e) => {
                  setSearchTerm(e.target.value);
                  setPage(1);
                }}
                className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-300 rounded text-xs focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            <button
              onClick={handleExportCsv}
              className="flex items-center space-x-1.5 text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 py-1.5 px-3 rounded font-medium border border-slate-300 transition"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Tải file CSV</span>
            </button>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-xs text-left border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <tr>
                  <th className="py-2 px-3 font-semibold">location_id</th>
                  <th className="py-2 px-3 font-semibold text-right">AADT</th>
                  <th className="py-2 px-3 font-semibold">osm_type</th>
                  <th className="py-2 px-3 font-semibold text-right">lanes</th>
                  <th className="py-2 px-3 font-semibold text-right">maxspeed</th>
                  <th className="py-2 px-3 font-semibold">flow_scope</th>
                  <th className="py-2 px-3 font-semibold">data_kind</th>
                  <th className="py-2 px-3 font-semibold">quality_flags</th>
                  <th className="py-2 px-3 font-semibold">ml_label_ok</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {currentRows.map((r, i) => {
                  const flags = Array.isArray(r.quality_flags)
                    ? r.quality_flags.join(', ')
                    : r.quality_flags || 'none';
                  return (
                    <tr key={r.location_id || i} className="hover:bg-slate-50">
                      <td className="py-1.5 px-3 font-mono font-medium text-slate-900">{r.location_id}</td>
                      <td className="py-1.5 px-3 text-right font-semibold text-blue-600">{fmt(r.value)}</td>
                      <td className="py-1.5 px-3">{r.osm_type}</td>
                      <td className="py-1.5 px-3 text-right">{fmt(r.osm_lanes)}</td>
                      <td className="py-1.5 px-3 text-right">{fmt(r.osm_maxspeed)}</td>
                      <td className="py-1.5 px-3">{r.flow_scope}</td>
                      <td className="py-1.5 px-3">
                        <span className="bg-slate-100 text-slate-700 text-[10px] px-1.5 py-0.5 rounded">
                          {r.data_kind}
                        </span>
                      </td>
                      <td className="py-1.5 px-3 text-slate-500">{flags}</td>
                      <td className="py-1.5 px-3">
                        {r.ml_label_ok ? (
                          <span className="text-emerald-600 font-semibold">Có</span>
                        ) : (
                          <span className="text-slate-400">Không</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex justify-between items-center text-xs text-slate-500 pt-2">
            <div>
              Hiển thị {(page - 1) * pageSize + 1} - {Math.min(page * pageSize, filteredRows.length)} trên{' '}
              {filteredRows.length.toLocaleString()} dòng
            </div>
            <div className="flex space-x-1">
              <button
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
                className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 rounded disabled:opacity-40"
              >
                Trước
              </button>
              <span className="px-2.5 py-1 font-semibold text-slate-700">
                {page} / {totalPages}
              </span>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(page + 1)}
                className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 rounded disabled:opacity-40"
              >
                Sau
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
