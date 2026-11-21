import React from 'react';
import { HealthResponse } from '../types';
import { fmtVn } from '../utils/timeutil';
import { RefreshCw, Database, AlertTriangle, CheckCircle, XCircle } from 'lucide-react';

interface HeaderProps {
  health: HealthResponse | null;
  useMock: boolean;
  onToggleMock: () => void;
  onRefresh: () => void;
  isLoading: boolean;
}

export const Header: React.FC<HeaderProps> = ({
  health,
  useMock,
  onToggleMock,
  onRefresh,
  isLoading
}) => {
  // console.log(health?.missing_artifacts)

  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-30 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-16">
          <div className="flex items-center space-x-3">
            <div className="bg-blue-600 text-white p-2 rounded-lg shadow-sm">
              <Database className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 leading-tight">
                Dashboard giao thông AADT
              </h1>
              <p className="text-xs text-slate-500">
                Hệ thống Giám sát & Dự báo Lưu lượng Giao thông – Web GIS
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-4">
            {/* Status Badge */}
            {health && (
              <div className="hidden md:flex items-center space-x-2 text-xs bg-slate-100 py-1.5 px-3 rounded-full text-slate-700">
                {health.status === 'ok' ? (
                  <CheckCircle className="w-3.5 h-3.5 text-emerald-500" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 text-amber-500" />
                )}
                <span>API: <strong className="font-semibold">{health.status}</strong></span>
                <span className="text-slate-300">|</span>
                <span>data_version: <code className="text-slate-900">{health.data_version || 'N/A'}</code></span>
                <span className="text-slate-300">|</span>
                <span>{health.rows_loaded?.toLocaleString() ?? 0} rows</span>
              </div>
            )}

            {/* Mock Toggle */}
            <button
              onClick={onToggleMock}
              className={`flex items-center space-x-1.5 text-xs font-medium px-3 py-1.5 rounded-lg border transition-colors ${useMock
                ? 'bg-amber-50 text-amber-800 border-amber-300 hover:bg-amber-100'
                : 'bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100'
                }`}
              title="Chuyển đổi giữa Backend thật và Mock Data"
            >
              <span className={`w-2 h-2 rounded-full ${useMock ? 'bg-amber-500' : 'bg-emerald-500'}`} />
              <span>{useMock ? 'Mock Data (Bật)' : 'Backend Thật'}</span>
            </button>

            {/* Refresh Button */}
            <button
              onClick={onRefresh}
              disabled={isLoading}
              className="flex items-center space-x-1.5 text-xs font-medium bg-blue-600 text-white px-3.5 py-1.5 rounded-lg hover:bg-blue-700 transition disabled:opacity-60 shadow-sm"
              title="Làm mới toàn bộ dữ liệu từ API"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">Làm mới</span>
            </button>
          </div>
        </div>
      </div>

      {/* Global Alerts */}
      {useMock && (
        <div className="bg-amber-50 border-b border-amber-200 px-4 py-2 text-xs text-amber-900 flex items-center justify-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>
            <strong>⚠ Đang chạy MOCK DATA (USE_MOCK=1)</strong> – Dữ liệu mô phỏng theo hợp đồng Team 7, không dùng cho demo cuối.
          </span>
        </div>
      )}

      {health?.status && health.status !== 'ok' && (
        <div className="bg-red-50 border-b border-red-200 px-4 py-2 text-xs text-red-900 flex items-center justify-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0" />
          <span>
            Backend ở trạng thái <strong>{health.status}</strong>
            {health.missing_artifacts && health.missing_artifacts.length > 0 && (
              <>
                {' – Artifact thiếu: '}
                {health.missing_artifacts.map(item => item.name).join(', ')}
              </>
            )}
          </span>
        </div>
      )}

      {health?.pipeline_status === 'failed' && (
        <div className="bg-orange-50 border-b border-orange-200 px-4 py-2 text-xs text-orange-950 flex items-center justify-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-orange-600 flex-shrink-0" />
          <span>
            Lần chạy pipeline gần nhất <strong>bị lỗi</strong>. Dashboard đang hiển thị dữ liệu của lần chạy thành công gần nhất ({fmtVn(health.last_updated)}). Xem chi tiết ở tab <strong>Tình trạng pipeline</strong>.
          </span>
        </div>
      )}
    </header>
  );
};
