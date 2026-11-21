import React, { useState, useEffect } from 'react';
import { HealthResponse, PipelineRun } from '../../types';
import { PIPELINE_STATUS_TEXT, STEP_TEXT } from '../../config';
import { fmtDuration, fmtVn, secondsBetween } from '../../utils/timeutil';
import { apiClient } from '../../services/apiClient';
import { TrendCharts } from './TrendCharts';
import {
  Activity,
  CheckCircle,
  XCircle,
  AlertCircle,
  ShieldCheck,
  Clock,
  Layers,
  ChevronDown,
  ChevronUp
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell
} from 'recharts';

interface PipelineStatusProps {
  health: HealthResponse | null;
}

const STEP_COLORS: Record<string, string> = {
  'Thành công': '#2ca02c',
  'Lỗi': '#d62728',
  'Bỏ qua': '#999999',
  'Chưa chạy': '#cfcfcf'
};

export const PipelineStatus: React.FC<PipelineStatusProps> = ({ health }) => {
  const [runs, setRuns] = useState<PipelineRun[]>([]);
  const [totalRuns, setTotalRuns] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const [showStepDetails, setShowStepDetails] = useState(false);

  useEffect(() => {
    async function fetchRuns() {
      setIsLoading(true);
      setError(null);
      try {
        const res = await apiClient.pipelineRuns(50);
        setRuns(res.runs);
        setTotalRuns(res.total);
        if (res.runs.length > 0) {
          setSelectedRunId(res.runs[0].run_id);
        }
      } catch (err: any) {
        setError(`Không tải được lịch sử pipeline: ${err.message || 'Lỗi mạng'}`);
      } finally {
        setIsLoading(false);
      }
    }
    fetchRuns();
  }, [health?.pipeline_run_id]);

  if (isLoading) {
    return (
      <div className="bg-white p-8 rounded-xl border border-slate-200 text-center text-xs text-slate-500 space-y-2">
        <Activity className="w-5 h-5 mx-auto text-blue-600 animate-spin" />
        <p>Đang tải lịch sử pipeline...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-900 p-4 rounded-xl text-xs flex items-center space-x-2">
        <XCircle className="w-4 h-4 text-red-600 flex-shrink-0" />
        <span>{error}</span>
      </div>
    );
  }

  if (runs.length === 0) {
    return (
      <div className="bg-white p-8 rounded-xl border border-slate-200 text-center text-xs text-slate-400 italic">
        Chưa có lần chạy pipeline nào.
      </div>
    );
  }

  const latestRun = runs[0];
  const selectedRun = runs.find((r) => r.run_id === selectedRunId) || latestRun;

  // Format steps for horizontal bar chart
  const stepsData = (selectedRun.steps || []).map((s) => {
    const statusText = STEP_TEXT[s.status] || s.status;
    return {
      step: s.name,
      seconds: s.seconds,
      status: statusText,
      color: STEP_COLORS[statusText] || '#64748b',
      message: s.message
    };
  });

  return (
    <div className="space-y-6">
      {/* Latest Run Status Banner */}
      <div className="rounded-xl border p-4 text-xs">
        {latestRun.status === 'success' ? (
          <div className="bg-emerald-50 border-emerald-200 text-emerald-900 -m-4 p-4 rounded-xl flex items-center space-x-3">
            <CheckCircle className="w-5 h-5 text-emerald-600 flex-shrink-0" />
            <div>
              <span className="font-bold text-sm">Lần chạy gần nhất thành công</span>
              <p className="text-[11px] text-emerald-700 mt-0.5">
                Hoàn tất lúc {fmtVn(latestRun.finished_at)}. Đầy đủ các bước tiền xử lý, kiểm tra chất lượng và huấn luyện.
              </p>
            </div>
          </div>
        ) : latestRun.status === 'no_new_data' ? (
          <div className="bg-blue-50 border-blue-200 text-blue-900 -m-4 p-4 rounded-xl flex items-center space-x-3">
            <AlertCircle className="w-5 h-5 text-blue-600 flex-shrink-0" />
            <div>
              <span className="font-bold text-sm">Lần chạy gần nhất không có gì mới</span>
              <p className="text-[11px] text-blue-700 mt-0.5">
                Chạy lúc {fmtVn(latestRun.finished_at)}. Không phát hiện dữ liệu nguồn mới cần xử lý.
              </p>
            </div>
          </div>
        ) : latestRun.status === 'failed' ? (
          <div className="bg-rose-50 border-rose-200 text-rose-950 -m-4 p-4 rounded-xl flex items-start space-x-3">
            <XCircle className="w-5 h-5 text-rose-600 flex-shrink-0 mt-0.5" />
            <div>
              <span className="font-bold text-sm">
                Lần chạy gần nhất bị lỗi ở bước `{latestRun.failed_step || 'không rõ'}`
              </span>
              <p className="text-[11px] text-rose-800 mt-0.5">
                Thời điểm: {fmtVn(latestRun.finished_at)}. Lý do: {latestRun.error || 'không có thông tin'}
              </p>
            </div>
          </div>
        ) : (
          <div className="bg-amber-50 border-amber-200 text-amber-900 -m-4 p-4 rounded-xl flex items-center space-x-3">
            <AlertCircle className="w-5 h-5 text-amber-600 flex-shrink-0" />
            <span>
              Lần chạy gần nhất có trạng thái <strong>{latestRun.status}</strong> lúc {fmtVn(latestRun.finished_at)}.
            </span>
          </div>
        )}
      </div>

      {/* Runs History Table */}
      <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-3">
        <div className="flex justify-between items-center">
          <h4 className="text-sm font-bold text-slate-800">Các lần chạy pipeline</h4>
          {totalRuns > runs.length && (
            <span className="text-[11px] text-slate-400">
              Đang hiển thị {runs.length} trên {totalRuns} lần chạy
            </span>
          )}
        </div>

        <div className="overflow-x-auto border border-slate-200 rounded-lg">
          <table className="w-full text-xs text-left border-collapse">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="py-2.5 px-3 font-semibold">Thời điểm</th>
                <th className="py-2.5 px-3 font-semibold">Đợt công bố</th>
                <th className="py-2.5 px-3 font-semibold">Trạng thái</th>
                <th className="py-2.5 px-3 font-semibold text-right">Tổng thời gian</th>
                <th className="py-2.5 px-3 font-semibold font-mono">Run ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {runs.map((r) => {
                const duration = fmtDuration(secondsBetween(r.started_at, r.finished_at));
                const isSuccess = r.status === 'success';
                const isFailed = r.status === 'failed';
                const isSelected = r.run_id === selectedRunId;

                return (
                  <tr
                    key={r.run_id}
                    onClick={() => setSelectedRunId(r.run_id)}
                    className={`cursor-pointer transition ${
                      isSelected ? 'bg-blue-50/70 font-semibold text-blue-950' : 'hover:bg-slate-50'
                    }`}
                  >
                    <td className="py-2 px-3">{fmtVn(r.started_at)}</td>
                    <td className="py-2 px-3">{r.release !== null && r.release !== undefined ? `Đợt ${r.release}` : '—'}</td>
                    <td className="py-2 px-3">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold ${
                          isSuccess
                            ? 'bg-emerald-100 text-emerald-800'
                            : isFailed
                            ? 'bg-rose-100 text-rose-800'
                            : 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {PIPELINE_STATUS_TEXT[r.status] || r.status}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-right">{duration}</td>
                    <td className="py-2 px-3 font-mono text-[11px] text-slate-500">{r.run_id}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Selected Run Details */}
      <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-100 gap-3">
          <div className="flex items-center space-x-2">
            <Layers className="w-4 h-4 text-blue-600" />
            <h4 className="text-sm font-bold text-slate-800">
              Chi tiết lần chạy: <span className="font-mono text-blue-600">{selectedRun.run_id}</span>
            </h4>
          </div>

          <div className="flex items-center space-x-2 text-xs">
            <span className="text-slate-500">Xem lần chạy khác:</span>
            <select
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="bg-slate-50 border border-slate-300 rounded px-2.5 py-1 text-xs font-semibold text-slate-800 focus:outline-none"
            >
              {runs.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {fmtVn(r.started_at)} · {PIPELINE_STATUS_TEXT[r.status] || r.status}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Steps Horizontal Bar Chart */}
        {stepsData.length > 0 ? (
          <div className="space-y-3">
            <div className="text-xs font-semibold text-slate-700">
              Thời gian từng bước (giây):
            </div>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={stepsData}
                  layout="vertical"
                  margin={{ top: 5, right: 30, left: 60, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f1f5f9" />
                  <XAxis type="number" tick={{ fontSize: 10, fill: '#64748b' }} unit="s" />
                  <YAxis type="category" dataKey="step" tick={{ fontSize: 10, fill: '#64748b' }} />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (active && payload && payload.length) {
                        const d = payload[0].payload;
                        return (
                          <div className="bg-slate-900 text-white text-xs p-2 rounded shadow-lg">
                            <div className="font-bold text-blue-300">Bước: {d.step}</div>
                            <div>Trạng thái: {d.status}</div>
                            <div>Thời gian: {d.seconds}s</div>
                            {d.message && <div className="text-slate-300 mt-1">Ghi chú: {d.message}</div>}
                          </div>
                        );
                      }
                      return null;
                    }}
                  />
                  <Bar dataKey="seconds" radius={[0, 4, 4, 0]}>
                    {stepsData.map((s, idx) => (
                      <Cell key={idx} fill={s.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Steps Table Expand */}
            <div>
              <button
                onClick={() => setShowStepDetails(!showStepDetails)}
                className="flex items-center space-x-1.5 text-xs text-blue-600 hover:text-blue-800 font-medium"
              >
                <span>Bảng trạng thái từng bước (11 bước)</span>
                {showStepDetails ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              </button>

              {showStepDetails && (
                <div className="mt-2 overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="py-2 px-3 font-semibold">Bước</th>
                        <th className="py-2 px-3 font-semibold">Trạng thái</th>
                        <th className="py-2 px-3 font-semibold text-right">Giây</th>
                        <th className="py-2 px-3 font-semibold">Ghi chú</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-slate-700">
                      {stepsData.map((s) => (
                        <tr key={s.step} className="hover:bg-slate-50">
                          <td className="py-1.5 px-3 font-medium text-slate-900">{s.step}</td>
                          <td className="py-1.5 px-3">
                            <span
                              style={{ color: s.color }}
                              className="font-bold text-[11px]"
                            >
                              {s.status}
                            </span>
                          </td>
                          <td className="py-1.5 px-3 text-right">{s.seconds}s</td>
                          <td className="py-1.5 px-3 text-slate-500">{s.message || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="text-xs text-slate-400 italic py-2">
            Lần chạy này không có thông tin chi tiết từng bước.
          </div>
        )}

        {/* Quality Gate Card */}
        <div className="border-t border-slate-100 pt-4 space-y-3">
          <div className="flex items-center space-x-2 font-bold text-xs text-slate-800">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            <span>Cổng chất lượng (Quality Gate)</span>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
              <span className="text-slate-500 text-[11px]">File đã kiểm tra</span>
              <div className="text-xl font-bold text-slate-900">
                {selectedRun.quality?.files_checked ?? '—'}
              </div>
            </div>
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
              <span className="text-slate-500 text-[11px]">File bị cổng chất lượng chặn</span>
              <div className={`text-xl font-bold ${(selectedRun.quality?.files_rejected ?? 0) > 0 ? 'text-rose-600' : 'text-slate-900'}`}>
                {selectedRun.quality?.files_rejected ?? '—'}
              </div>
            </div>
          </div>

          {selectedRun.quality?.problems && selectedRun.quality.problems.length > 0 ? (
            <div className="overflow-x-auto border border-rose-200 rounded-lg bg-rose-50/50">
              <table className="w-full text-xs text-left border-collapse">
                <thead className="bg-rose-100/70 text-rose-900 border-b border-rose-200">
                  <tr>
                    <th className="py-2 px-3 font-semibold">File vi phạm</th>
                    <th className="py-2 px-3 font-semibold">Lý do từ chối</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rose-100 text-rose-950">
                  {selectedRun.quality.problems.map((p, idx) => (
                    <tr key={idx}>
                      <td className="py-1.5 px-3 font-mono text-[11px]">{p.file}</td>
                      <td className="py-1.5 px-3">{p.problems.join('; ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-[11px] text-slate-400 italic">
              Không có file nào bị chặn trong lần chạy này.
            </div>
          )}
        </div>
      </div>

      {/* Historical Trends */}
      <TrendCharts runs={runs} />
    </div>
  );
};
