import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import { Activity, ArrowLeftRight, LayoutDashboard, Map as MapIcon, Menu } from 'lucide-react'
import type { City, HealthInfo, TabKey, TrafficFilters, TrafficRow } from './lib/types'
import { getCities, getHealth, getTraffic } from './lib/api'
import { capabilityLabel } from './lib/labels'
import { fmtInt } from './lib/format'
import Sidebar from './components/Sidebar'
import Hero from './components/Hero'
import { EmptyState, ErrorNote, Notice, Spinner } from './components/ui'

const Overview = lazy(() => import('./components/Overview'))
const MapView = lazy(() => import('./components/MapView'))
const Compare = lazy(() => import('./components/Compare'))
const Health = lazy(() => import('./components/Health'))

const TABS: Array<{ key: TabKey; label: string; icon: typeof LayoutDashboard }> = [
  { key: 'overview', label: 'Tổng quan', icon: LayoutDashboard },
  { key: 'map', label: 'Bản đồ', icon: MapIcon },
  { key: 'compare', label: 'So sánh', icon: ArrowLeftRight },
  { key: 'health', label: 'Sức khỏe trạm', icon: Activity },
]

export default function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null)
  const [cities, setCities] = useState<City[]>([])
  const [metaLoading, setMetaLoading] = useState(true)
  const [metaError, setMetaError] = useState<string | null>(null)

  const [city, setCity] = useState('London')
  const [year, setYear] = useState(2025)
  const [metric, setMetric] = useState('AADT')
  const [flow, setFlow] = useState('')
  const [clean, setClean] = useState(false)
  const [limit, setLimit] = useState(5000)

  const [rows, setRows] = useState<TrafficRow[]>([])
  const [unit, setUnit] = useState<string | null>(null)
  const [dataLoading, setDataLoading] = useState(false)
  const [dataError, setDataError] = useState<string | null>(null)

  const [tab, setTab] = useState<TabKey>('overview')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const initialized = useRef(false)
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([])

  useEffect(() => {
    const controller = new AbortController()
    setMetaLoading(true)
    Promise.all([getHealth(controller.signal), getCities(controller.signal)])
      .then(([healthInfo, cityList]) => {
        if (controller.signal.aborted) return
        setHealth(healthInfo)
        setCities(cityList)
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return
        setMetaError(reason instanceof Error ? reason.message : 'Lỗi không xác định')
      })
      .finally(() => {
        if (!controller.signal.aborted) setMetaLoading(false)
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (initialized.current || cities.length === 0) return
    initialized.current = true
    const preferred = cities.find((item) => item.city === 'London') ?? cities[0]
    setCity(preferred.city)
    setYear(Math.max(...preferred.years))
    setMetric(preferred.metric_types.includes('AADT') ? 'AADT' : preferred.metric_types[0])
  }, [cities])

  const cityMeta = cities.find((item) => item.city === city)

  const filters: TrafficFilters = { city, year, metric, flow, clean }

  useEffect(() => {
    if (!cityMeta) return
    const controller = new AbortController()
    setDataLoading(true)
    setDataError(null)
    getTraffic(filters, limit, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return
        setRows(result.rows)
        setUnit(result.meta.unit ?? null)
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return
        setDataError(reason instanceof Error ? reason.message : 'Lỗi không xác định')
      })
      .finally(() => {
        if (!controller.signal.aborted) setDataLoading(false)
      })
    return () => controller.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [city, year, metric, flow, clean, limit, cityMeta])

  const handleCity = (value: string) => {
    const meta = cities.find((item) => item.city === value)
    setCity(value)
    if (!meta) return
    setYear(meta.years.includes(year) ? year : Math.max(...meta.years))
    setMetric(
      meta.metric_types.includes(metric)
        ? metric
        : meta.metric_types.includes('AADT')
          ? 'AADT'
          : meta.metric_types[0],
    )
  }

  const reset = () => {
    if (!cities.length) return
    const preferred = cities.find((item) => item.city === 'London') ?? cities[0]
    setCity(preferred.city)
    setYear(Math.max(...preferred.years))
    setMetric(preferred.metric_types.includes('AADT') ? 'AADT' : preferred.metric_types[0])
    setFlow('')
    setClean(false)
    setLimit(5000)
    setTab('overview')
  }

  const onTabKey = (event: React.KeyboardEvent, index: number) => {
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return
    event.preventDefault()
    const delta = event.key === 'ArrowRight' ? 1 : -1
    const next = (index + delta + TABS.length) % TABS.length
    setTab(TABS[next].key)
    tabRefs.current[next]?.focus()
  }

  const missingCapabilities = Array.from(
    new Set(
      (health?.missing_artifacts ?? [])
        .map((item) => item.capability)
        .filter((value): value is string => Boolean(value)),
    ),
  ).map(capabilityLabel)

  if (metaLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <div className="w-full max-w-md">
          <Spinner label="Đang nạp danh sách thành phố…" />
        </div>
      </div>
    )
  }

  if (metaError) {
    return (
      <div className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-4 p-6">
        <ErrorNote message={metaError} />
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="self-start rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white"
        >
          Thử lại
        </button>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-bg">
      <Sidebar
        cities={cities}
        city={city}
        year={year}
        metric={metric}
        flow={flow}
        clean={clean}
        limit={limit}
        health={health}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onCity={handleCity}
        onYear={setYear}
        onMetric={setMetric}
        onFlow={setFlow}
        onClean={setClean}
        onLimit={setLimit}
        onReset={reset}
      />

      <div className="lg:pl-72">
        <div className="sticky top-0 z-20 flex items-center gap-3 border-b border-line bg-bg/90 px-4 py-3 backdrop-blur lg:hidden">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            className="rounded-lg border border-line bg-surface p-2 text-ink-2"
            aria-label="Mở bộ lọc"
          >
            <Menu size={18} />
          </button>
          <span className="text-sm font-semibold text-ink">AADT · Giao thông đô thị</span>
        </div>

        <main className="mx-auto max-w-[1380px] px-4 pb-16 pt-4 sm:px-6 lg:px-8 lg:pt-6">
          <Hero health={health} cities={cities} />

          {health && health.status !== 'ok' && (
            <div className="mt-4">
              <Notice tone="warn">
                Một số phân tích chưa sẵn sàng
                {missingCapabilities.length ? `: ${missingCapabilities.join(', ')}` : ''}. Dữ liệu lưu lượng
                và sức khỏe trạm vẫn dùng bình thường.
              </Notice>
            </div>
          )}

          <div
            role="tablist"
            aria-label="Khu vực phân tích"
            className="mt-5 flex gap-4 overflow-x-auto border-b border-line sm:gap-6"
          >
            {TABS.map((item, index) => {
              const Icon = item.icon
              const active = tab === item.key
              return (
                <button
                  key={item.key}
                  ref={(element) => {
                    tabRefs.current[index] = element
                  }}
                  role="tab"
                  aria-selected={active}
                  aria-controls={`panel-${item.key}`}
                  id={`tab-${item.key}`}
                  tabIndex={active ? 0 : -1}
                  onClick={() => setTab(item.key)}
                  onKeyDown={(event) => onTabKey(event, index)}
                  className={clsx(
                    'flex shrink-0 items-center gap-2 border-b-2 px-0.5 py-3 text-[13px] font-semibold transition sm:text-sm',
                    active
                      ? 'border-primary text-ink'
                      : 'border-transparent text-muted hover:text-ink',
                  )}
                >
                  <Icon size={15} className="hidden sm:block" aria-hidden="true" />
                  {item.label}
                </button>
              )
            })}
          </div>

          <div
            role="tabpanel"
            id={`panel-${tab}`}
            aria-labelledby={`tab-${tab}`}
            className="mt-5"
          >
            <Suspense fallback={<Spinner label="Đang tải giao diện…" />}>
            {tab === 'overview' &&
              (dataLoading ? (
                <Spinner label="Đang tải dữ liệu…" />
              ) : dataError ? (
                <ErrorNote message={dataError} />
              ) : rows.length === 0 ? (
                <div className="space-y-3">
                  <EmptyState
                    title="Không có dữ liệu với bộ lọc này"
                    body="Thử đổi năm, chỉ tiêu hoặc bỏ chọn nhãn sạch."
                  />
                  <button
                    type="button"
                    onClick={reset}
                    className="rounded-lg border border-line-strong bg-surface px-4 py-2 text-sm font-semibold text-ink"
                  >
                    Đặt lại bộ lọc
                  </button>
                </div>
              ) : cityMeta ? (
                <>
                  {unit && unit !== 'vehicles_per_day' && (
                    <div className="mb-3">
                      <Notice tone="warn">Dữ liệu trả về dùng đơn vị “{unit}”, khác đơn vị chuẩn xe/ngày.</Notice>
                    </div>
                  )}
                  <Overview
                    cityMeta={cityMeta}
                    rows={rows}
                    year={year}
                    metric={metric}
                    limit={limit}
                    filters={filters}
                  />
                </>
              ) : null)}

            {tab === 'map' &&
              (cityMeta ? (
                <MapView
                  rows={rows}
                  cityMeta={cityMeta}
                  city={city}
                  year={year}
                  limit={limit}
                  caps={health?.capabilities ?? {}}
                />
              ) : null)}

            {tab === 'compare' && <Compare cities={cities} />}

            {tab === 'health' &&
              (cityMeta ? (
                <Health
                  cityMeta={cityMeta}
                  year={year}
                  metric={metric}
                  flow={flow}
                  clean={clean}
                  limit={limit}
                />
              ) : null)}
            </Suspense>
          </div>

          <footer className="mt-10 border-t border-line pt-4 text-xs leading-relaxed text-muted">
            Nguồn dữ liệu: harmonized_traffic_data · Nền bản đồ © OpenStreetMap contributors. AADT là lưu
            lượng trung bình ngày, không phải mức ùn tắc. {fmtInt(health?.rows_loaded)} bản ghi ·{' '}
            {cityMeta?.country ?? ''}.
          </footer>
        </main>
      </div>
    </div>
  )
}
