import React from 'react';
import { TrafficRow, CityMeta, FilterState } from '../../types';
import { fmt, pct } from '../../utils/formatters';
import { AlertTriangle, Hash, MapPin, Activity, Calendar, CheckCircle2, ShieldCheck, HelpCircle } from 'lucide-react';

interface KpiCardsProps {
  rows: TrafficRow[];
  cityMeta: CityMeta;
  filters: FilterState;
}

export const KpiCards: React.FC<KpiCardsProps> = ({ rows, cityMeta, filters }) => {
  const n = rows.length;
  const isLimitReached = n >= filters.limit;

  // Calculate unique locations
  const uniqueLocations = new Set(rows.map((r) => r.location_id)).size;

  // Calculate median & mean AADT
  // Number(null) is 0, so missing values are dropped before converting
  const values = rows
    .filter((r) => r.value !== null && r.value !== undefined)
    .map((r) => Number(r.value))
    .filter((v) => Number.isFinite(v))
    .sort((a, b) => a - b);
  const sum = values.reduce((acc, v) => acc + v, 0);
  const mean = values.length > 0 ? sum / values.length : 0;
  let median = 0;
  if (values.length > 0) {
    const mid = Math.floor(values.length / 2);
    median = values.length % 2 !== 0 ? values[mid] : (values[mid - 1] + values[mid]) / 2;
  }

  // OSM matched rate
  const matchedCount = rows.filter((r) => r.osm_match_status === 'matched').length;
  const osmMatchedRate = rows.length > 0 ? matchedCount / rows.length : null;

  // ml_label_ok rate
  const mlOkCount = rows.filter((r) => Boolean(r.ml_label_ok)).length;
  const mlOkRate = rows.length > 0 ? mlOkCount / rows.length : 0;

  // Missing lanes & maxspeed
  const missingLanes = rows.filter((r) => r.osm_lanes === null || r.osm_lanes === undefined).length;
  const missingSpeed = rows.filter((r) => r.osm_maxspeed === null || r.osm_maxspeed === undefined).length;

  // Data kind breakdown
  const kindCounts: Record<string, number> = {};
  for (const r of rows) {
    kindCounts[r.data_kind] = (kindCounts[r.data_kind] || 0) + 1;
  }

  return (
    <div className="space-y-4">
      {isLimitReached && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 px-3.5 py-2 rounded-lg text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>
            Đã chạm giới hạn <strong>{filters.limit.toLocaleString()}</strong> bản ghi: KPI chỉ tính trên phần đã tải, có thể chưa phải toàn bộ thành phố.
          </span>
        </div>
      )}

      {/* Row 1 of KPI cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">Số bản ghi đã tải</span>
            <Hash className="w-4 h-4 text-blue-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900">{fmt(n)}</div>
          <div className="text-[11px] text-slate-400 mt-1">Giới hạn: {filters.limit.toLocaleString()}</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">Số location (đã tải)</span>
            <MapPin className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900">{fmt(uniqueLocations)}</div>
          <div className="text-[11px] text-slate-400 mt-1">Điểm đo duy nhất</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">Median {filters.metric}</span>
            <Activity className="w-4 h-4 text-violet-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900">{fmt(median)}</div>
          <div className="text-[11px] text-slate-400 mt-1">xe/ngày (trung vị)</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">Mean {filters.metric}</span>
            <Activity className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900">{fmt(mean)}</div>
          <div className="text-[11px] text-slate-400 mt-1">xe/ngày (trung bình)</div>
        </div>
      </div>

      {/* Row 2 of KPI cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">Khoảng năm (city)</span>
            <Calendar className="w-4 h-4 text-sky-500" />
          </div>
          <div className="text-xl font-bold text-slate-900">
            {cityMeta.year_min}–{cityMeta.year_max}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">{cityMeta.city}</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">OSM matched</span>
            <CheckCircle2 className="w-4 h-4 text-teal-500" />
          </div>
          <div className="text-xl font-bold text-slate-900">{pct(osmMatchedRate)}</div>
          <div className="text-[11px] text-slate-400 mt-1">{matchedCount} / {n} điểm khớp</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">ml_label_ok</span>
            <ShieldCheck className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="text-xl font-bold text-slate-900">{pct(mlOkRate)}</div>
          <div className="text-[11px] text-slate-400 mt-1">Đủ điều kiện huấn luyện ML</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition">
          <div className="flex items-center justify-between text-slate-500 mb-1">
            <span className="text-xs font-semibold">Missing lanes / maxspeed</span>
            <HelpCircle className="w-4 h-4 text-rose-500" />
          </div>
          <div className="text-xl font-bold text-slate-900">
            {missingLanes} / {missingSpeed}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">Số trường bị thiếu</div>
        </div>
      </div>

      {/* Sub-caption details */}
      <div className="bg-slate-100 px-3.5 py-2 rounded-lg text-xs text-slate-600 flex flex-wrap items-center gap-x-4 gap-y-1">
        <div>
          <strong className="text-slate-800">Tỷ lệ data_kind: </strong>
          {Object.entries(kindCounts)
            .map(([k, c]) => `${k}: ${((c / n) * 100).toFixed(1)}%`)
            .join(' · ')}
        </div>
        <div className="text-slate-300">|</div>
        <div>
          <strong className="text-slate-800">ml_label_ok toàn city (metadata): </strong>
          {pct(cityMeta.ml_label_ok_rate)}
        </div>
      </div>
    </div>
  );
};
