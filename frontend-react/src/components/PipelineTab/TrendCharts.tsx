import React from 'react';
import { PipelineRun } from '../../types';
import { fmtVn } from '../../utils/timeutil';
import { REASON_TEXT } from '../../config';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend
} from 'recharts';

interface TrendChartsProps {
  runs: PipelineRun[];
}

export const TrendCharts: React.FC<TrendChartsProps> = ({ runs }) => {
  // Sort chronological for trends
  const chrono = [...runs].sort((a, b) => a.started_at.localeCompare(b.started_at));

  // 1. New rows by city and year
  const newRowsData: any[] = [];
  const cityYearKeys = new Set<string>();

  for (const r of chrono) {
    const timeLabel = fmtVn(r.started_at);
    const entry: any = { time: timeLabel, run_id: r.run_id };
    if (r.new_data) {
      for (const x of r.new_data) {
        if (x.layer1_rows !== undefined) {
          const key = `${x.city} ${x.year}`;
          cityYearKeys.add(key);
          entry[key] = (entry[key] || 0) + x.layer1_rows;
        }
      }
    }
    newRowsData.push(entry);
  }

  // 2. MAE trend data
  const maeData = chrono
    .filter((r) => r.model && r.model.trained && r.model.mae_new !== null && r.model.mae_new !== undefined)
    .map((r) => ({
      time: fmtVn(r.started_at),
      mae: r.model?.mae_new,
      mae_current: r.model?.mae_current,
      promoted: Boolean(r.model?.promoted),
      reason: REASON_TEXT[r.model?.reason || ''] || r.model?.reason || '',
      modelVersion: r.model?.model_version
    }));

  // 3. Total clean rows
  const cleanRowsData = chrono
    .filter((r) => r.data && r.data.rows_clean !== undefined)
    .map((r) => ({
      time: fmtVn(r.started_at),
      rows_clean: r.data?.rows_clean
    }));

  const colors = ['#2563eb', '#059669', '#d97706', '#dc2626', '#7c3aed', '#db2777'];

  return (
    <div className="space-y-6">
      {/* 1. New Rows Trend */}
      <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-3">
        <h4 className="text-sm font-bold text-slate-800">
          Số dòng mới theo thành phố và năm
        </h4>
        {cityYearKeys.size > 0 ? (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={newRowsData} margin={{ top: 10, right: 15, left: 10, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {Array.from(cityYearKeys).map((key, idx) => (
                  <Bar
                    key={key}
                    dataKey={key}
                    name={key}
                    stackId="a"
                    fill={colors[idx % colors.length]}
                    radius={[2, 2, 0, 0]}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="text-xs text-slate-400 italic py-4 text-center">
            Chưa có dữ liệu mới nào được thêm.
          </div>
        )}
      </div>

      {/* 2. MAE Trend */}
      <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-3">
        <h4 className="text-sm font-bold text-slate-800">
          MAE của model qua các lần train
        </h4>
        {maeData.length > 0 ? (
          <div className="space-y-4">
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={maeData} margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                  <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                  <YAxis
                    domain={['auto', 'auto']}
                    tick={{ fontSize: 10, fill: '#64748b' }}
                    label={{ value: 'MAE (xe/ngày)', angle: -90, position: 'insideLeft', fontSize: 10 }}
                  />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (active && payload && payload.length) {
                        const d = payload[0].payload;
                        return (
                          <div className="bg-slate-900 text-white text-xs p-2.5 rounded shadow-lg">
                            <div className="font-semibold text-blue-300">{d.time}</div>
                            <div>MAE mới: {d.mae} xe/ngày</div>
                            {d.mae_current && <div>MAE trước đó: {d.mae_current}</div>}
                            <div className="mt-1">
                              Thay model: <strong className={d.promoted ? 'text-emerald-400' : 'text-amber-400'}>{d.promoted ? 'Có' : 'Không'}</strong>
                            </div>
                            {d.reason && <div className="text-slate-400 text-[10px]">{d.reason}</div>}
                          </div>
                        );
                      }
                      return null;
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="mae"
                    stroke="#64748b"
                    strokeWidth={2}
                    dot={(props: any) => {
                      const { cx, cy, payload } = props;
                      const fill = payload.promoted ? '#16a34a' : '#ea580c';
                      return <circle cx={cx} cy={cy} r={6} fill={fill} stroke="#ffffff" strokeWidth={2} />;
                    }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {/* Train details table */}
            <div className="overflow-x-auto border border-slate-200 rounded-lg">
              <table className="w-full text-xs text-left border-collapse">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-2 px-3 font-semibold">Lần chạy</th>
                    <th className="py-2 px-3 font-semibold text-right">MAE mới</th>
                    <th className="py-2 px-3 font-semibold text-right">MAE đang dùng</th>
                    <th className="py-2 px-3 font-semibold">Thay model</th>
                    <th className="py-2 px-3 font-semibold">Lý do</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {maeData.map((d, i) => (
                    <tr key={i} className="hover:bg-slate-50">
                      <td className="py-1.5 px-3 font-medium text-slate-900">{d.time}</td>
                      <td className="py-1.5 px-3 text-right font-bold text-blue-600">{d.mae}</td>
                      <td className="py-1.5 px-3 text-right text-slate-500">{d.mae_current ?? '—'}</td>
                      <td className="py-1.5 px-3">
                        {d.promoted ? (
                          <span className="bg-emerald-100 text-emerald-800 text-[10px] font-semibold px-2 py-0.5 rounded">
                            Model được thay
                          </span>
                        ) : (
                          <span className="bg-orange-100 text-orange-800 text-[10px] font-semibold px-2 py-0.5 rounded">
                            Giữ model cũ
                          </span>
                        )}
                      </td>
                      <td className="py-1.5 px-3 text-slate-600">{d.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="text-xs text-slate-400 italic py-4 text-center">
            Chưa có lần huấn luyện model nào.
          </div>
        )}
      </div>

      {/* 3. Total rows clean */}
      <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-3">
        <h4 className="text-sm font-bold text-slate-800">Tổng số dòng traffic_clean</h4>
        {cleanRowsData.length > 0 ? (
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={cleanRowsData} margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} domain={['auto', 'auto']} />
                <Tooltip
                  formatter={(val: any) => [Number(val).toLocaleString() + ' dòng', 'Số dòng']}
                />
                <Line
                  type="monotone"
                  dataKey="rows_clean"
                  stroke="#10b981"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: '#10b981' }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="text-xs text-slate-400 italic py-4 text-center">
            Chưa có thông tin tổng số dòng.
          </div>
        )}
      </div>
    </div>
  );
};
