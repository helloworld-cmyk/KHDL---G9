import type { City, HealthInfo } from '../lib/types'
import { fmtInt } from '../lib/format'

export default function Hero({ health, cities }: { health: HealthInfo | null; cities: City[] }) {
  const years = cities.flatMap((city) => city.years ?? [])
  const minYear = years.length ? Math.min(...years) : 2015
  const maxYear = years.length ? Math.max(...years) : 2025
  const count = health?.cities_loaded ?? cities.length
  const chips = [
    { label: 'Thành phố', value: String(count) },
    { label: 'Giai đoạn', value: `${minYear}–${maxYear}` },
    { label: 'Bản ghi', value: fmtInt(health?.rows_loaded) },
    { label: 'Đơn vị', value: 'xe/ngày' },
  ]

  return (
    <section className="hero px-5 py-8 sm:px-8 sm:py-9">
      <div className="relative z-10">
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-blue-300">
          Web GIS · Giao thông đô thị
        </p>
        <h1 className="mt-3 max-w-3xl text-[clamp(1.7rem,2.7vw,2.35rem)] font-semibold leading-[1.12] tracking-[-0.02em] text-white">
          Lưu lượng AADT trên {count} thành phố châu Âu
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-slate-300 sm:text-[0.98rem]">
          Dữ liệu lưu lượng theo ngày cho {count} thành phố, {minYear}–{maxYear}. Bản đồ, thống kê
          và kiểm toán chất lượng trong cùng một giao diện.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          {chips.map((chip) => (
            <span
              key={chip.label}
              className="inline-flex items-center gap-2 rounded-full border border-slate-500/30 bg-slate-950/40 px-3 py-1 text-xs text-slate-200 backdrop-blur-sm"
            >
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-slate-400">
                {chip.label}
              </span>
              <span className="font-mono text-[0.76rem] text-slate-100">{chip.value}</span>
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}
