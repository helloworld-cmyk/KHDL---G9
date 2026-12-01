import React from 'react';
import { Construction, Info } from 'lucide-react';
import type { HealthResponse } from '../../types';
import { capabilityOk } from '../../utils/formatters';
import { CapabilityGate, ScreenFrame } from './ScreenFrame';

interface PlannedScreenProps {
  code?: string;
  title: string;
  description: string;
  health: HealthResponse | null;
  capability: { name: string; label: string };
  /** Các khối nội dung dự kiến, theo đúng mục trong kế hoạch. */
  blocks: { title: string; body: string }[];
  note?: string;
}

/**
 * Khung của màn hình đã có route nhưng phần nội dung do việc khác phụ trách
 * (Bối cảnh thành phố, F2). Không giả lập số liệu: chỉ bày cấu trúc khối và trạng thái API.
 */
export const PlannedScreen: React.FC<PlannedScreenProps> = ({
  code,
  title,
  description,
  health,
  capability,
  blocks,
  note
}) => {
  const ready = capabilityOk(health?.capabilities, capability.name, false);

  return (
    <ScreenFrame
      code={code}
      title={title}
      description={description}
      capability={{ health, name: capability.name, label: capability.label }}
      actions={
        <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-600">
          <Construction className="h-3.5 w-3.5" />
          Đang hoàn thiện
        </span>
      }
    >
      {!ready && health && (
        <CapabilityGate
          health={health}
          name={capability.name}
          title={`Chưa có dữ liệu cho màn hình ${title}`}
        />
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {blocks.map((b) => (
          <article
            key={b.title}
            className="rounded-xl border border-dashed border-slate-300 bg-white/70 p-4"
          >
            <h3 className="text-sm font-semibold text-slate-700">{b.title}</h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">{b.body}</p>
            <div className="mt-3 space-y-1.5" aria-hidden>
              <div className="h-2 w-2/3 rounded bg-slate-100" />
              <div className="h-2 w-1/2 rounded bg-slate-100" />
              <div className="h-2 w-4/5 rounded bg-slate-100" />
            </div>
          </article>
        ))}
      </div>

      <p className="flex items-start gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-[11px] leading-relaxed text-slate-500">
        <Info className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-slate-400" />
        {note ||
          'Khung và route đã sẵn sàng; phần nội dung sẽ được nối ở bước tích hợp màn hình. Chưa hiển thị số liệu giả.'}
      </p>
    </ScreenFrame>
  );
};
