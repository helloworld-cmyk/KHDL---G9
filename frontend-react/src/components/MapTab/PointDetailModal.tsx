import React from 'react';
import { TrafficRow } from '../../types';
import { fmt } from '../../utils/formatters';
import { X, MapPin, AlertCircle } from 'lucide-react';

const POPUP_FIELDS = [
  'city',
  'location_id',
  'year',
  'direction',
  'metric_type',
  'value',
  'unit',
  'data_kind',
  'flow_scope',
  'quality_flags',
  'ml_label_ok',
  'osm_type',
  'osm_lanes',
  'osm_maxspeed',
  'osm_oneway_implied',
  'osm_match_status',
  'cluster_id',
  'cluster_method',
  'lisa_quadrant',
  'lisa_p_value',
  'lisa_q_value',
  'significance',
  'betweenness_length',
  'betweenness_time',
  'degree_avg',
  'closeness_avg',
  'intersection_density_300m',
  'betweenness',
  'degree',
  'closeness',
  'density'
];

const PLAIN_INTEGER_FIELDS = new Set(['year', 'cluster_id', 'degree']);

interface PointDetailModalProps {
  point: TrafficRow | null;
  onClose: () => void;
}

export const PointDetailModal: React.FC<PointDetailModalProps> = ({ point, onClose }) => {
  if (!point) return null;

  return (
    <div className="fixed inset-y-0 right-0 z-40 w-full sm:w-96 bg-white shadow-2xl border-l border-slate-200 flex flex-col transform transition-transform duration-300">
      {/* Drawer Header */}
      <div className="p-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
        <div className="flex items-center space-x-2">
          <MapPin className="w-5 h-5 text-blue-600" />
          <div>
            <h3 className="font-bold text-sm text-slate-900">Chi tiết điểm đo</h3>
            <div className="text-xs font-mono text-blue-600 font-semibold">{point.location_id}</div>
          </div>
        </div>
        <button
          onClick={onClose}
          className="text-slate-400 hover:text-slate-700 p-1 rounded-lg hover:bg-slate-200 transition"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Drawer Content */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Key stats summary card */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-xs text-blue-900 space-y-1">
          <div className="flex justify-between">
            <span className="font-medium text-blue-700">Lưu lượng (AADT):</span>
            <strong className="text-sm font-bold text-blue-900">
              {fmt(point.value)} {point.unit || 'xe/ngày'}
            </strong>
          </div>
          <div className="flex justify-between">
            <span className="font-medium text-blue-700">Tọa độ:</span>
            <span className="font-mono text-[11px]">
              {point.lat.toFixed(4)}, {point.lon.toFixed(4)}
            </span>
          </div>
        </div>

        {/* Full Fields Table */}
        <div className="border border-slate-200 rounded-lg overflow-hidden">
          <table className="w-full text-xs text-left border-collapse">
            <thead className="bg-slate-100 text-slate-700">
              <tr>
                <th className="py-2 px-3 font-semibold w-2/5 border-b border-slate-200">Trường</th>
                <th className="py-2 px-3 font-semibold w-3/5 border-b border-slate-200">Giá trị</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-800">
              {POPUP_FIELDS.map((k) => {
                const isPlainInt = PLAIN_INTEGER_FIELDS.has(k);
                const rawVal = point[k];
                const displayVal = fmt(rawVal, '', !isPlainInt);

                return (
                  <tr key={k} className="hover:bg-slate-50">
                    <td className="py-1.5 px-3 font-medium text-slate-500 font-mono text-[11px]">{k}</td>
                    <td className="py-1.5 px-3 font-medium text-slate-900">{displayVal}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Caveat */}
        <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-[11px] text-slate-600 flex items-start space-x-2">
          <AlertCircle className="w-4 h-4 text-slate-400 flex-shrink-0 mt-0.5" />
          <p>
            Cluster/LISA là kết quả mô tả/tương quan; HH ≠ ùn tắc; AADT ≠ congestion. Dự báo / cluster không phải quan hệ nhân quả.
          </p>
        </div>
      </div>
    </div>
  );
};
