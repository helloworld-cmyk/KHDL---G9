import type { ReactNode } from 'react'
import clsx from 'clsx'
import { CircleAlert, CircleCheck, Info, Loader2, TriangleAlert } from 'lucide-react'

export const PRIMARY = '#1E40AF'
export const ACCENT = '#D97706'
export const LINE = '#E2E8F0'
export const MUTED = '#5A6B80'

export const chartTooltip = {
  backgroundColor: '#0B1220',
  border: 'none',
  borderRadius: 8,
  color: '#F8FAFC',
  fontSize: 12,
  padding: '8px 10px',
}

type Tone = 'accent' | 'good' | 'bad' | ''

const TONE_BAR: Record<Tone, string> = {
  accent: 'bg-accent',
  good: 'bg-good',
  bad: 'bg-bad',
  '': 'bg-line',
}

export function Kpi({
  label,
  value,
  unit,
  note,
  tone = '',
}: {
  label: string
  value: ReactNode
  unit?: string
  note?: string
  tone?: Tone
}) {
  return (
    <article className="relative overflow-hidden rounded-xl border border-line bg-surface p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <span className={clsx('absolute inset-x-0 top-0 h-[3px]', TONE_BAR[tone])} />
      <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">{label}</div>
      <div className="mt-1.5 font-mono text-[1.55rem] font-semibold leading-none text-ink tabular">
        {value}
        {unit && <span className="ml-1.5 font-sans text-xs font-normal text-muted">{unit}</span>}
      </div>
      {note && <div className="mt-1.5 text-xs leading-snug text-muted">{note}</div>}
    </article>
  )
}

export function KpiGrid({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">{children}</div>
  )
}

export function Section({
  title,
  sub,
  aside,
  children,
}: {
  title: string
  sub?: string
  aside?: string
  children?: ReactNode
}) {
  return (
    <section className="mt-7">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3 border-b border-line pb-2">
        <div>
          <h2 className="text-[1.05rem] font-semibold tracking-[-0.01em] text-ink">{title}</h2>
          {sub && <p className="mt-0.5 text-sm leading-relaxed text-muted">{sub}</p>}
        </div>
        {aside && <span className="font-mono text-xs text-muted">{aside}</span>}
      </div>
      {children}
    </section>
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={clsx('rounded-xl border border-line bg-surface p-4', className)}>{children}</div>
  )
}

export function ChartCard({
  title,
  hint,
  height = 300,
  children,
}: {
  title: string
  hint?: string
  height?: number
  children: ReactNode
}) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink">{title}</h3>
        {hint && <span className="text-xs text-muted">{hint}</span>}
      </div>
      <div style={{ height }}>{children}</div>
    </div>
  )
}

export function Chip({ children, tone = '' }: { children: ReactNode; tone?: Tone }) {
  const styles: Record<Tone, string> = {
    accent: 'border-amber-200 bg-accent-50 text-accent-ink',
    good: 'border-teal-200 bg-teal-50 text-good',
    bad: 'border-red-200 bg-red-50 text-bad',
    '': 'border-line bg-surface-2 text-ink-2',
  }
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs', styles[tone])}>
      {children}
    </span>
  )
}

type NoticeTone = 'info' | 'warn' | 'error' | 'success'

const NOTICE: Record<NoticeTone, { border: string; icon: ReactNode; label: string }> = {
  info: { border: 'border-l-primary', icon: <Info size={16} />, label: 'Thông tin' },
  warn: { border: 'border-l-accent', icon: <TriangleAlert size={16} />, label: 'Lưu ý' },
  error: { border: 'border-l-bad', icon: <CircleAlert size={16} />, label: 'Lỗi' },
  success: { border: 'border-l-good', icon: <CircleCheck size={16} />, label: 'Ổn' },
}

export function Notice({
  tone = 'info',
  title,
  children,
}: {
  tone?: NoticeTone
  title?: string
  children: ReactNode
}) {
  const style = NOTICE[tone]
  return (
    <div
      className={clsx(
        'flex gap-3 rounded-xl border border-line border-l-4 bg-surface px-4 py-3 text-sm leading-relaxed text-ink-2',
        style.border,
      )}
      role={tone === 'error' ? 'alert' : undefined}
    >
      <span
        className={clsx(
          'mt-0.5 shrink-0',
          tone === 'warn' && 'text-accent',
          tone === 'error' && 'text-bad',
          tone === 'success' && 'text-good',
          tone === 'info' && 'text-primary',
        )}
        aria-hidden="true"
      >
        {style.icon}
      </span>
      <div>
        {title && <div className="font-semibold text-ink">{title}</div>}
        <div>{children}</div>
      </div>
    </div>
  )
}

export function EmptyState({
  title,
  body,
  icon,
}: {
  title: string
  body: string
  icon?: ReactNode
}) {
  return (
    <div className="flex flex-col items-start gap-1 rounded-xl border border-dashed border-line-strong bg-surface px-5 py-6 text-sm text-muted">
      {icon && <div className="mb-1 text-muted">{icon}</div>}
      <strong className="text-[0.95rem] font-semibold text-ink">{title}</strong>
      <span>{body}</span>
    </div>
  )
}

export function Spinner({ label = 'Đang tải dữ liệu…' }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-line bg-surface px-4 py-5 text-sm text-muted">
      <Loader2 size={18} className="animate-spin text-primary" aria-hidden="true" />
      {label}
    </div>
  )
}

export function ErrorNote({ message }: { message: string }) {
  return (
    <Notice tone="error" title="Không tải được dữ liệu">
      {message}
    </Notice>
  )
}

export function StatRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-line py-2 text-sm last:border-0">
      <span className="text-ink-2">{label}</span>
      <span className="font-mono text-ink tabular">{value}</span>
    </div>
  )
}
