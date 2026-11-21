import React from 'react';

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
