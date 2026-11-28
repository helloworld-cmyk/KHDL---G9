import React from 'react';
import { AlertTriangle, CheckCircle2, Database, Info, Loader2 } from 'lucide-react';
import type { HealthResponse, MissingArtifact } from '../../types';
import { capabilityOk } from '../../utils/formatters';

/**
 * Khung chung của các màn hình mở rộng (LA-3.1): tiêu đề + mã chức năng + trạng thái
 * capability + vùng nội dung. Mọi màn hình F5 / Bối cảnh thành phố / F8 / F2 dùng khung này
 * để thanh điều hướng, khoảng cách và cảnh báo thống nhất.
 */
interface ScreenFrameProps {
  code?: string;
  title: string;
  description?: React.ReactNode;
  /** Badge capability tự động ở góc phải (dùng health.capabilities). */
  capability?: { health: HealthResponse | null; name: string; label: string };
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export const ScreenFrame: React.FC<ScreenFrameProps> = ({
  code,
  title,
  description,
  capability,
  actions,
  children
}) => (
  <section className="space-y-5">
    <header className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            {code && (
              <span className="rounded-md bg-blue-50 px-2 py-0.5 font-mono text-[11px] font-bold text-blue-700 ring-1 ring-inset ring-blue-200">
                {code}
              </span>
            )}
            <h2 className="text-lg font-bold leading-tight text-slate-900">{title}</h2>
          </div>
          {description && (
            <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-500">{description}</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {capability && (
            <CapabilityBadge
              health={capability.health}
              name={capability.name}
              label={capability.label}
            />
          )}
          {actions}
        </div>
      </div>
    </header>
    {children}
  </section>
);

/** Trạng thái capability của một artifact/API, đọc từ GET /health. */
export const CapabilityBadge: React.FC<{
  health: HealthResponse | null;
  name: string;
  label: string;
}> = ({ health, name, label }) => {
  const known = health?.capabilities != null && name in health.capabilities;
  const ok = capabilityOk(health?.capabilities, name, false);
  const tone = !health
    ? 'border-slate-200 bg-slate-50 text-slate-500'
    : ok
      ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
      : 'border-amber-200 bg-amber-50 text-amber-900';
  const Icon = !health ? Loader2 : ok ? CheckCircle2 : AlertTriangle;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold ${tone}`}
      title={known ? undefined : 'Backend chưa khai báo capability này'}
    >
      <Icon className={`h-3.5 w-3.5 ${!health ? 'animate-spin' : ''}`} />
      <span>{label}:</span>
      <span className="font-mono">{!health ? 'đang kiểm tra' : ok ? 'sẵn sàng' : 'chưa có artifact'}</span>
    </span>
  );
};

const findMissing = (health: HealthResponse | null, name: string): MissingArtifact | undefined =>
  health?.missing_artifacts?.find(
    (m) => m.capability === name || m.name === name || m.capability?.startsWith(`${name}_`)
  );

/**
 * Chặn màn hình khi artifact/API chưa có, kèm lý do backend trả về.
 * Không vẽ biểu đồ rỗng: người dùng biết ngay dữ liệu nào còn thiếu.
 */
export const CapabilityGate: React.FC<{
  health: HealthResponse | null;
  name: string;
  title: string;
  detail?: string;
}> = ({ health, name, title, detail }) => {
  const missing = findMissing(health, name);
  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-950">
      <div className="flex items-start gap-3">
        <Database className="mt-0.5 h-5 w-5 flex-shrink-0 text-amber-600" />
        <div className="space-y-1.5">
          <h3 className="font-bold">{title}</h3>
          <p className="text-xs leading-relaxed">
            {detail ||
              'Backend chưa có artifact/API cho chức năng này nên chưa thể hiển thị số liệu. Màn hình sẽ tự bật khi capability chuyển sang sẵn sàng.'}
          </p>
          {missing && (
            <p className="rounded-md border border-amber-200 bg-white/70 px-2.5 py-1.5 font-mono text-[11px] text-amber-900">
              {missing.name} · {missing.reason || missing.message}
            </p>
          )}
          <p className="flex items-center gap-1.5 text-[11px] text-amber-800">
            <Info className="h-3.5 w-3.5" />
            Có thể bật <strong>Mock Data</strong> ở thanh trên để xem trước giao diện.
          </p>
        </div>
      </div>
    </div>
  );
};
