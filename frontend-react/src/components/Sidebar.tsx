import clsx from 'clsx'
import { Database, RotateCcw, SlidersHorizontal, X } from 'lucide-react'
import type { City, HealthInfo } from '../lib/types'
import { ALL_FLOWS, flowLabel, metricLabel } from '../lib/labels'
import { fmtInt } from '../lib/format'

interface SidebarProps {
  cities: City[]
  city: string
  year: number
  metric: string
  flow: string
  clean: boolean
  limit: number
  health: HealthInfo | null
  open: boolean
  onClose: () => void
  onCity: (value: string) => void
  onYear: (value: number) => void
  onMetric: (value: string) => void
  onFlow: (value: string) => void
  onClean: (value: boolean) => void
  onLimit: (value: number) => void
  onReset: () => void
}

const labelClass = 'text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400'
const controlClass =
  'w-full rounded-lg border border-sidebar-line bg-sidebar-2 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-blue-400'

export default function Sidebar({
  cities,
  city,
  year,
  metric,
  flow,
  clean,
  limit,
  health,
  open,
  onClose,
  onCity,
  onYear,
  onMetric,
  onFlow,
  onClean,
  onLimit,
  onReset,
}: SidebarProps) {
  const cityMeta = cities.find((item) => item.city === city)
  const years = [...(cityMeta?.years ?? [])].sort((a, b) => b - a)
  const metrics = cityMeta?.metric_types ?? []
  const ok = health?.status === 'ok'

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/55 backdrop-blur-[1px] lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
      <aside
        className={clsx(
          'fixed inset-y-0 left-0 z-50 flex w-72 flex-col bg-sidebar text-slate-200 transition-transform duration-200 lg:z-30 lg:translate-x-0',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
        aria-label="Bộ lọc"
      >
        <div className="flex items-start justify-between px-4 pb-3 pt-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 font-mono text-[11px] font-semibold text-white">
                AADT
              </span>
              <div>
                <div className="text-sm font-semibold text-white">Giao thông đô thị</div>
                <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400">Web GIS</div>
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 hover:bg-sidebar-2 hover:text-white lg:hidden"
            aria-label="Đóng bộ lọc"
          >
            <X size={18} />
          </button>
        </div>

        <div className="scroll-thin flex-1 overflow-y-auto px-4 pb-4">
          <div className="mb-2 flex items-center gap-2 text-slate-300">
            <SlidersHorizontal size={14} aria-hidden="true" />
            <h2 className="text-[11px] font-semibold uppercase tracking-[0.14em]">Bộ lọc</h2>
          </div>

          <div className="space-y-3">
            <label className="block">
              <span className={labelClass}>Thành phố</span>
              <select
                className={clsx(controlClass, 'mt-1')}
                value={city}
                onChange={(event) => onCity(event.target.value)}
              >
                {cities.map((item) => (
                  <option key={item.city} value={item.city}>
                    {item.city}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className={labelClass}>Năm</span>
              <select
                className={clsx(controlClass, 'mt-1')}
                value={year}
                onChange={(event) => onYear(Number(event.target.value))}
              >
                {years.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className={labelClass}>Chỉ tiêu</span>
              <select
                className={clsx(controlClass, 'mt-1')}
                value={metric}
                onChange={(event) => onMetric(event.target.value)}
              >
                {metrics.map((value) => (
                  <option key={value} value={value}>
                    {metricLabel(value)}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className={labelClass}>Phạm vi đo</span>
              <select
                className={clsx(controlClass, 'mt-1')}
                value={flow}
                onChange={(event) => onFlow(event.target.value)}
              >
                <option value="">{ALL_FLOWS}</option>
                {['whole_road', 'one_direction', 'both_on_oneway_way', 'unknown'].map((value) => (
                  <option key={value} value={value}>
                    {flowLabel(value)}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-start gap-2 pt-1 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={clean}
                onChange={(event) => onClean(event.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-sidebar-line bg-sidebar-2 accent-blue-500"
              />
              <span>
                Chỉ dùng nhãn sạch
                <span className="block text-[11px] leading-snug text-slate-400">
                  Bỏ số liệu mô hình và ước tính của nhà cung cấp.
                </span>
              </span>
            </label>

            <div className="pt-1">
              <div className="flex items-center justify-between">
                <span className={labelClass}>Số điểm tối đa</span>
                <span className="font-mono text-xs text-slate-300">{fmtInt(limit)}</span>
              </div>
              <input
                type="range"
                min={500}
                max={5000}
                step={500}
                value={limit}
                onChange={(event) => onLimit(Number(event.target.value))}
                className="mt-2 w-full"
                aria-label="Số điểm tối đa"
              />
            </div>

            <button
              type="button"
              onClick={onReset}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-sidebar-line px-3 py-2 text-sm text-slate-200 transition hover:border-blue-400 hover:bg-sidebar-2 hover:text-white"
            >
              <RotateCcw size={14} aria-hidden="true" />
              Đặt lại bộ lọc
            </button>
          </div>
        </div>

        <div className="border-t border-sidebar-line px-4 py-3 text-[11px] leading-relaxed text-slate-400">
          <div className="flex items-center gap-2">
            <span
              className={clsx('h-1.5 w-1.5 rounded-full', ok ? 'bg-emerald-400' : 'bg-amber-400')}
              aria-hidden="true"
            />
            <span>{ok ? 'Dữ liệu trực tuyến' : 'Một phần dữ liệu'}</span>
            <Database size={12} className="ml-auto" aria-hidden="true" />
          </div>
          <div className="mt-1">
            {fmtInt(health?.rows_loaded)} bản ghi · {cities.length} thành phố
          </div>
        </div>
      </aside>
    </>
  )
}
