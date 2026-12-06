import React from 'react';
import type { NetworkStats } from '../../utils/geo';
import {
  NETWORK_COVERAGE_PCT,
  NETWORK_COVERAGE_THRESHOLD_PCT,
  NETWORK_LOW_CONFIDENCE_COLOR,
  NETWORK_LOW_POINT_COLOR,
  NETWORK_LOW_CONFIDENCE_COVERAGE,
  NETWORK_LOW_CONFIDENCE_TYPES
} from '../../utils/geo';
import { VC_BUCKETS } from '../../utils/bottleneck';

export const LISA_COLORS: Record<string, string> = {
  HH: 'rgb(215, 25, 28)',
  LL: 'rgb(44, 123, 182)',
  HL: 'rgb(253, 174, 97)',
  LH: 'rgb(171, 217, 233)',
  'Not Significant': 'rgb(180, 180, 180)'
};

export const LISA_TEXT: Record<string, string> = {
  HH: 'HH – cao/cao',
  LL: 'LL – thấp/thấp',
  HL: 'HL – cao/thấp',
  LH: 'LH – thấp/cao',
  'Not Significant': 'Không có ý nghĩa'
};

export const CLUSTER_PAL = [
  'rgb(31, 119, 180)',
  'rgb(255, 127, 14)',
  'rgb(44, 160, 44)',
  'rgb(214, 39, 40)',
  'rgb(148, 103, 189)',
  'rgb(140, 86, 75)'
];

interface MapLegendProps {
  mode: string;
}

export const MapLegend: React.FC<MapLegendProps> = ({ mode }) => {
  return (
    <div className="bg-white/95 backdrop-blur-xs p-3 rounded-lg border border-slate-200 shadow-sm text-xs">
      <div className="font-semibold text-slate-700 mb-1.5">Chú giải ({mode}):</div>
      {mode === 'LISA' ? (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(LISA_COLORS).map(([k, color]) => (
            <span
              key={k}
              style={{ backgroundColor: color }}
              className="text-white text-[11px] font-medium px-2 py-0.5 rounded shadow-2xs"
            >
              {LISA_TEXT[k] || k}
            </span>
          ))}
        </div>
      ) : mode === 'Cluster' ? (
        <div className="flex flex-wrap gap-1.5">
          {CLUSTER_PAL.slice(0, 5).map((color, idx) => (
            <span
              key={idx}
              style={{ backgroundColor: color }}
              className="text-white text-[11px] font-medium px-2 py-0.5 rounded shadow-2xs"
            >
              Cluster {idx}
            </span>
          ))}
        </div>
      ) : mode === 'Graph' ? (
        <div className="space-y-1">
          <div className="h-3 w-48 rounded bg-gradient-to-r from-emerald-500 via-yellow-400 to-rose-600 border border-slate-300" />
          <div className="flex justify-between text-[10px] text-slate-500 w-48">
            <span>Thấp (xanh lục)</span>
            <span>Cao (đỏ)</span>
          </div>
          <div className="text-[10px] text-slate-400">Xám mờ = thiếu giá trị (không phải 0)</div>
        </div>
      ) : (
        <div className="space-y-1">
          <div className="h-3 w-48 rounded bg-gradient-to-r from-blue-600 via-indigo-500 to-rose-600 border border-slate-300" />
          <div className="flex justify-between text-[10px] text-slate-500 w-48">
            <span>AADT thấp (xanh)</span>
            <span>AADT cao (đỏ)</span>
          </div>
          <div className="text-[10px] text-slate-400">Thang logarit tự động theo dải dữ liệu</div>
        </div>
      )}
    </div>
  );
};

const fmtShort = (v: number): string =>
  v >= 1_000_000
    ? `${(v / 1_000_000).toFixed(1)}M`
    : v >= 1_000
      ? `${Math.round(v / 1_000)}k`
      : Math.round(v).toLocaleString('en-US');

const fmtCoverage = (v: number): string => `${v.toFixed(1).replace('.', ',')}%`;

/**
 * Chú giải lớp F1 (7.8):
 * - dự báo AADT kèm khoảng 80% (CQR), độ phủ thực 78,5% (spatial CV);
 * - cạnh xám = ngoài phạm vi model;
 * - viền tím đứt nét = loại đường có độ phủ spatial dưới 75% (khoảng kém tin cậy).
 */
export const NetworkAadtLegend: React.FC<{
  stats: NetworkStats;
  total?: number;
  truncated?: boolean;
  loading?: boolean;
}> = ({ stats, total, truncated = false, loading = false }) => (
  <div className="rounded-lg border border-slate-200 bg-white/95 p-3 text-xs shadow-sm backdrop-blur-xs">
    <div className="mb-1.5 flex items-center justify-between gap-2 font-semibold text-slate-700">
      <span>F1 · AADT toàn mạng</span>
      {loading && <span className="text-[10px] font-normal text-blue-600">đang tải…</span>}
    </div>

    <div className="h-3 w-56 rounded border border-slate-300 bg-gradient-to-r from-blue-700 via-amber-500 to-red-600" />
    <div className="mt-0.5 flex w-56 justify-between text-[10px] text-slate-500">
      <span>{fmtShort(stats.min)} xe/ngày</span>
      <span>{fmtShort(stats.max)}</span>
    </div>

    <div className="mt-2 flex items-center gap-1.5 text-[10px] text-slate-600">
      <span className="inline-block h-0 w-6 border-t-2 border-dashed border-slate-400" />
      <span>Ngoài phạm vi model (tô xám, không dự báo)</span>
    </div>

    <div
      className="mt-1 flex items-start gap-1.5 text-[10px] text-slate-600"
      title={`Độ phủ spatial của: ${NETWORK_LOW_CONFIDENCE_TYPES.map(
        (t) => `${t} ${fmtCoverage(NETWORK_LOW_CONFIDENCE_COVERAGE[t])}`
      ).join(', ')} — tất cả dưới ngưỡng ${NETWORK_COVERAGE_THRESHOLD_PCT}%`}
    >
      <span
        className="mt-1 inline-block h-0 w-6 flex-shrink-0 border-t-[3px] border-dashed"
        style={{ borderColor: NETWORK_LOW_CONFIDENCE_COLOR }}
      />
      <span>
        Loại đường <strong>khoảng kém tin cậy</strong> (độ phủ &lt;{' '}
        {NETWORK_COVERAGE_THRESHOLD_PCT}%): {NETWORK_LOW_CONFIDENCE_TYPES.join(', ')}
      </span>
    </div>

    <div className="mt-1 flex items-start gap-1.5 text-[10px] text-slate-600">
      <span
        className="mt-1 inline-block h-0 w-6 flex-shrink-0 border-t-2 opacity-40"
        style={{ borderColor: NETWORK_LOW_POINT_COLOR }}
      />
      <span>
        <strong>Dự báo kém tin cậy</strong>: loại đường mà ở thành phố này hơn 5% dự báo lệch khỏi
        khoảng 80%; vẽ mảnh và mờ, giá trị đã ép vào khoảng
      </span>
    </div>

    <div className="mt-1.5 border-t border-slate-100 pt-1.5 text-[10px] leading-relaxed text-slate-500">
      <div>
        Khoảng 80% (CQR), độ phủ thực <strong>{fmtCoverage(NETWORK_COVERAGE_PCT)}</strong> (spatial CV;
        ngưỡng G2 {NETWORK_COVERAGE_THRESHOLD_PCT}–85% — đạt). Trung vị rộng{' '}
        <strong>{stats.medianInterval != null ? fmtShort(stats.medianInterval) : '—'}</strong> xe/ngày.
        Bấm một cạnh để xem q10–q90.
      </div>
      <div className="mt-0.5">
        {stats.inScope.toLocaleString('en-US')} cạnh trong phạm vi
        {stats.lowConfidence > 0 ? ` (${stats.lowConfidence.toLocaleString('en-US')} kém tin cậy)` : ''} ·{' '}
        {stats.outOfScope.toLocaleString('en-US')} ngoài phạm vi
        {stats.withoutGeometry > 0 ? ` · ${stats.withoutGeometry} thiếu hình học` : ''}
      </div>
      {truncated && total != null && (
        <div className="mt-0.5 font-medium text-amber-700">
          Đang vẽ {stats.total.toLocaleString('en-US')}/{total.toLocaleString('en-US')} cạnh
          (giới hạn trang của API).
        </div>
      )}
    </div>
  </div>
);

/**
 * Chú giải màn hình F8: màu trạm theo V/C và kiểu nét của lát cắt đang hiển thị.
 * Số trên chú giải là số phần tử *đang vẽ* (đúng biến thể người dùng chọn).
 */
export const VcLegend: React.FC<{
  chiDoan: number;
  coNut: number;
  coNutNodes?: number;
  hiddenNodes?: number;
  hiddenNodesCertain?: number;
}> = ({ chiDoan, coNut, coNutNodes = 0, hiddenNodes = 0, hiddenNodesCertain = 0 }) => (
  <div className="rounded-lg border border-slate-200 bg-white/95 p-3 text-xs shadow-sm backdrop-blur-xs">
    <div className="mb-1.5 font-semibold text-slate-700">F8 · V/C ở trạm</div>
    <div className="flex overflow-hidden rounded border border-slate-300">
      {VC_BUCKETS.map((b) => (
        <span key={b.label} style={{ backgroundColor: b.color }} className="h-3 flex-1" />
      ))}
    </div>
    <div className="mt-0.5 flex w-56 justify-between text-[10px] text-slate-500">
      <span>V/C thấp</span>
      <span>≥ 1,0 (vượt)</span>
    </div>
    <div className="mt-1.5 grid grid-cols-2 gap-1 text-[10px] text-slate-600">
      <span className="flex items-center gap-1">
        <span className="h-1.5 w-5 rounded bg-[#16a34a]" /> &lt; 0,5
      </span>
      <span className="flex items-center gap-1">
        <span className="h-1.5 w-5 rounded bg-[#d97706]" /> 0,7–0,9
      </span>
      <span className="flex items-center gap-1">
        <span className="h-1.5 w-5 rounded bg-[#ea580c]" /> 0,9–1,0
      </span>
      <span className="flex items-center gap-1">
        <span className="h-1.5 w-5 rounded bg-[#dc2626]" /> ≥ 1,0
      </span>
    </div>

    <div className="mt-2 space-y-1 border-t border-slate-100 pt-1.5 text-[10px] text-slate-600">
      <div className="font-semibold text-slate-700">Lát cắt nhỏ nhất</div>
      {chiDoan > 0 && (
        <div className="flex items-center gap-1.5">
          <span className="h-1 w-6 rounded bg-[#1d4ed8]" />
          Cạnh — chỉ giới hạn đoạn ({chiDoan})
        </div>
      )}
      {coNut > 0 && (
        <div className="flex items-center gap-1.5">
          <span className="h-1 w-6 rounded bg-[#b91c1c]" />
          Cạnh — có giới hạn nút ({coNut})
        </div>
      )}
      {coNutNodes > 0 && (
        <div className="flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-full border-2 border-white bg-[#7f1d1d] shadow" />
          Nút giao của lát cắt ({coNutNodes})
        </div>
      )}
      {hiddenNodes > 0 && (
        <div className="flex items-center gap-1.5">
          <span className="h-3.5 w-3.5 rounded-full border-2 border-white bg-[#6d28d9] shadow" />
          Nút cổ chai ẩn ({hiddenNodes}
          {hiddenNodesCertain > 0 ? ` · ${hiddenNodesCertain} chắc` : ''})
        </div>
      )}
      {chiDoan + coNut + coNutNodes === 0 && (
        <div className="text-slate-400">Không có phần tử lát cắt cho thành phố này.</div>
      )}
    </div>
  </div>
);
