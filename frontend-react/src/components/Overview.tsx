import { useEffect, useMemo, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { City, EdaRow, TemporalSeries, TrafficFilters, TrafficRow } from '../lib/types'
import { computeStats, countBy, flagCounts, histogram, roadRanges } from '../lib/stats'
import { getEda, getTemporal } from '../lib/api'
import { dataKindLabel, flagLabel, flowLabel, metricLabel, osmTypeLabel } from '../lib/labels'
import { fmtCompact, fmtInt, fmtPct } from '../lib/format'
import {
  ACCENT,
  ChartCard,
  EmptyState,
  Kpi,
  KpiGrid,
  LINE,
  MUTED,
  Notice,
  PRIMARY,
  Section,
  chartTooltip,
} from './ui'

interface OverviewProps {
  cityMeta: City
  rows: TrafficRow[]
  year: number
  metric: string
  limit: number
  filters: TrafficFilters
}

const axisTick = { fontSize: 11, fill: MUTED }
const axisLine = { stroke: LINE }

export default function Overview({ cityMeta, rows, year, metric, limit, filters }: OverviewProps) {
  const stats = useMemo(() => computeStats(rows), [rows])
  const bins = useMemo(() => histogram(rows), [rows])
  const ranges = useMemo(() => roadRanges(rows), [rows])
  const kinds = useMemo(() => countBy(rows, 'data_kind'), [rows])
  const flows = useMemo(() => countBy(rows, 'flow_scope'), [rows])
  const flags = useMemo(() => flagCounts(rows), [rows])
  const [eda, setEda] = useState<EdaRow[] | null>(null)
  const [edaLoading, setEdaLoading] = useState(true)
  const [edaNote, setEdaNote] = useState<string | null>(null)
  const [series, setSeries] = useState<TemporalSeries | null>(null)
  const [seriesLoading, setSeriesLoading] = useState(true)
  const [seriesNote, setSeriesNote] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setEdaLoading(true)
    setSeriesLoading(true)
    setEda(null)
    setSeries(null)
    setEdaNote(null)
    setSeriesNote(null)
    getEda(filters, controller.signal)
      .then((rows) => {
        if (controller.signal.aborted) return
        setEda(rows)
        if (rows.length === 0) setEdaNote('Không có dòng thống kê EDA cho bộ lọc này.')
      })
      .catch(() => {
        if (!controller.signal.aborted) setEdaNote('Thống kê EDA chưa có cho thành phố này.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setEdaLoading(false)
      })
    getTemporal(filters, controller.signal)
      .then((rows) => {
        if (controller.signal.aborted) return
        const item = rows[0] ?? null
        setSeries(item)
        if (!item || item.points.length === 0) setSeriesNote('Chuỗi xu hướng chưa có cho thành phố này.')
      })
      .catch(() => {
        if (!controller.signal.aborted) setSeriesNote('Chuỗi xu hướng chưa có cho thành phố này.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setSeriesLoading(false)
      })
    return () => controller.abort()
  }, [filters.city, filters.metric, filters.flow])

  const missingLanes = useMemo(() => rows.filter((row) => row.osm_lanes === null).length, [rows])
  const missingSpeed = useMemo(() => rows.filter((row) => row.osm_maxspeed === null).length, [rows])

  const warnings: string[] = []
  const kindSet = new Set(rows.map((row) => row.data_kind))
  const flagSet = new Set(rows.flatMap((row) => row.quality_flags))
  if (kindSet.has('modelled')) warnings.push('Có dữ liệu mô hình (modelled) – không phải số đếm thực địa.')
  if (kindSet.has('provider_estimated')) warnings.push('Một phần dữ liệu là ước tính của nhà cung cấp.')
  if (kindSet.has('proxy')) warnings.push('Có dữ liệu đại diện (proxy) – không phải AADT đo trực tiếp.')
  if (flagSet.has('same_value_copies')) warnings.push('Nhiều bản ghi trùng giá trị (same_value_copies) – cần kiểm tra.')
  if (flagSet.has('station_moved')) warnings.push('Trạm đo có thể đã di chuyển (station_moved).')

  const logValues = ranges.flatMap((range) => [range.p10, range.p90]).map((value) => Math.log10(value))
  const logMin = logValues.length ? Math.min(...logValues) : 0
  const logMax = logValues.length ? Math.max(...logValues) : 1
  const span = Math.max(logMax - logMin, 0.001)

  return (
    <div>
      <Section
        title={`${cityMeta.city} · ${year}`}
        sub={`${metricLabel(metric)} · xe/ngày. Quy mô mẫu, phân bố lưu lượng và chất lượng ghép OpenStreetMap.`}
      />

      {warnings.length > 0 && (
        <div className="mb-4">
          <Notice tone="warn">
            <ul className="list-disc space-y-1 pl-4">
              {warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </Notice>
        </div>
      )}

      <KpiGrid>
        <Kpi
          label="Bản ghi đang xem"
          value={fmtInt(stats.n)}
          note={`tối đa ${fmtInt(limit)} điểm`}
          tone={stats.n >= limit ? 'accent' : ''}
        />
        <Kpi label="Điểm đo" value={fmtInt(new Set(rows.map((row) => row.location_id)).size)} note="vị trí duy nhất" />
        <Kpi label="Trung vị" value={fmtInt(stats.median)} unit="xe/ngày" note="50% điểm đo thấp hơn mức này" />
        <Kpi label="Trung bình" value={fmtInt(stats.mean)} unit="xe/ngày" note="nhạy với điểm lưu lượng lớn" />
        <Kpi
          label="Khớp OSM"
          value={fmtPct(stats.osm)}
          tone={stats.osm >= 0.9 ? 'good' : 'accent'}
          note="điểm ghép được với OpenStreetMap"
        />
        <Kpi label="Nhãn sạch" value={fmtPct(stats.clean)} note="dùng được cho phân tích" />
        <Kpi
          label="Thiếu số làn / tốc độ"
          value={`${fmtInt(missingLanes)} / ${fmtInt(missingSpeed)}`}
          note="thuộc tính OSM còn thiếu"
        />
        <Kpi
          label="Giai đoạn dữ liệu"
          value={`${cityMeta.year_min}–${cityMeta.year_max}`}
          note="toàn bộ dữ liệu thành phố"
        />
      </KpiGrid>

      <p className="mt-2 text-xs text-muted">
        Nguồn dữ liệu:{' '}
        {kinds
          .map((item) => `${dataKindLabel(item.key)} ${((item.count / rows.length) * 100).toFixed(1)}%`)
          .join(' · ')}{' '}
        · Nhãn sạch toàn thành phố: {fmtPct(cityMeta.ml_label_ok_rate)}
      </p>

      <Section title="Hình dạng dữ liệu" sub="Phân bố và cơ cấu của các điểm đo trong bộ lọc." />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ChartCard title="Phân bố lưu lượng" hint="thang log10 · số điểm đo" height={300}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={bins} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={LINE} vertical={false} />
              <XAxis dataKey="label" tick={axisTick} axisLine={axisLine} tickLine={false} interval={4} />
              <YAxis tick={axisTick} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={chartTooltip} formatter={(value) => [fmtInt(Number(value)), 'Số điểm']} />
              <Bar dataKey="count" fill={PRIMARY} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <div className="rounded-xl border border-line bg-surface p-4">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">Lưu lượng theo loại đường</h3>
            <span className="text-xs text-muted">P10 – P90 · chấm là trung vị</span>
          </div>
          {ranges.length === 0 ? (
            <div className="mt-3">
              <EmptyState title="Chưa đủ dữ liệu" body="Cần ít nhất 3 điểm cho mỗi loại đường." />
            </div>
          ) : (
            <div className="mt-5 space-y-3">
              {ranges.map((range) => {
                const left = ((Math.log10(range.p10) - logMin) / span) * 100
                const width = ((Math.log10(range.p90) - Math.log10(range.p10)) / span) * 100
                const dot = ((Math.log10(range.median) - logMin) / span) * 100
                return (
                  <div key={range.type} className="grid grid-cols-[92px_1fr_auto] items-center gap-3">
                    <span className="truncate text-xs text-ink-2">{range.label}</span>
                    <div className="relative h-2.5 rounded-full bg-slate-100">
                      <div
                        className="absolute inset-y-0 rounded-full bg-blue-200"
                        style={{ left: `${Math.max(0, left)}%`, width: `${Math.max(width, 0.6)}%` }}
                      />
                      <div
                        className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary ring-2 ring-white"
                        style={{ left: `${Math.min(100, Math.max(0, dot))}%` }}
                      />
                    </div>
                    <span className="font-mono text-[11px] text-muted">{fmtCompact(range.median)}</span>
                  </div>
                )
              })}
              <div className="flex justify-between border-t border-line pt-2 font-mono text-[10px] text-muted">
                <span>{fmtCompact(10 ** logMin)}</span>
                <span>{fmtCompact(10 ** logMax)}</span>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <ChartCard title="Cơ cấu nguồn dữ liệu" height={240}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={kinds.map((item) => ({ name: dataKindLabel(item.key), count: item.count }))} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={LINE} horizontal={false} />
              <XAxis type="number" tick={axisTick} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 10, fill: MUTED }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={chartTooltip} formatter={(value) => [fmtInt(Number(value)), 'Số bản ghi']} />
              <Bar dataKey="count" fill={PRIMARY} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Cơ cấu phạm vi đo" height={240}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={flows.map((item) => ({ name: flowLabel(item.key), count: item.count }))} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={LINE} horizontal={false} />
              <XAxis type="number" tick={axisTick} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 10, fill: MUTED }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={chartTooltip} formatter={(value) => [fmtInt(Number(value)), 'Số bản ghi']} />
              <Bar dataKey="count" fill={PRIMARY} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Cờ chất lượng" height={240}>
          {flags.length === 0 ? (
            <div className="flex h-full items-center text-sm text-muted">Không có cờ chất lượng.</div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={flags.slice(0, 6).map((item) => ({ name: flagLabel(item.flag), count: item.count }))} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={LINE} horizontal={false} />
                <XAxis type="number" tick={axisTick} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 9, fill: MUTED }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={chartTooltip} formatter={(value) => [fmtInt(Number(value)), 'Số bản ghi']} />
                <Bar dataKey="count" fill={ACCENT} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </div>

      <Section
        title="Xu hướng theo năm"
        sub={`Chuỗi lưu lượng trung vị theo năm của ${cityMeta.city} từ dữ liệu Team 3.`}
      />
      {seriesLoading ? (
        <div className="text-sm text-muted">Đang tải chuỗi xu hướng…</div>
      ) : seriesNote ? (
        <Notice tone="info">{seriesNote}</Notice>
      ) : series && series.points.length > 0 ? (
        <ChartCard
          title={`Lưu lượng theo năm · ${cityMeta.city}`}
          hint={
            Number.isFinite(series.theil_sen_slope)
              ? `Theil–Sen ${Number(series.theil_sen_slope).toFixed(1)} xe/năm`
              : undefined
          }
          height={280}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series.points} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={LINE} vertical={false} />
              <XAxis dataKey="year" tick={axisTick} axisLine={axisLine} tickLine={false} />
              <YAxis tickFormatter={(value) => fmtCompact(Number(value))} tick={axisTick} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={chartTooltip}
                labelFormatter={(label) => `Năm ${label}`}
                formatter={(value) => [fmtInt(Number(value)), 'Xe/ngày']}
              />
              <Line type="monotone" dataKey="value" stroke={PRIMARY} strokeWidth={2.4} dot={{ r: 3 }} activeDot={{ r: 5 }} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
      ) : null}

      <Section
        title="Thống kê theo loại đường"
        sub="Số liệu EDA theo loại đường và phạm vi đo (Team 2), dùng cùng bộ lọc thành phố/chỉ tiêu/phạm vi."
      />
      {edaLoading ? (
        <div className="text-sm text-muted">Đang tải thống kê EDA…</div>
      ) : edaNote ? (
        <Notice tone="info">{edaNote}</Notice>
      ) : eda && eda.length > 0 ? (
        <details className="rounded-xl border border-line bg-surface">
          <summary className="flex items-center justify-between px-4 py-3 text-sm font-semibold text-ink">
            Bảng thống kê EDA ({fmtInt(eda.length)} dòng)
            <ChevronDown size={16} className="text-muted" aria-hidden="true" />
          </summary>
          <div className="max-h-[420px] overflow-auto border-t border-line">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-surface-2 text-[10px] uppercase tracking-[0.06em] text-muted">
                <tr>
                  <th className="px-3 py-2 font-semibold">Loại đường</th>
                  <th className="px-3 py-2 font-semibold">Phạm vi</th>
                  <th className="px-3 py-2 font-semibold">Năm</th>
                  <th className="px-3 py-2 text-right font-semibold">Số điểm</th>
                  <th className="px-3 py-2 text-right font-semibold">Trung vị</th>
                  <th className="px-3 py-2 text-right font-semibold">P10</th>
                  <th className="px-3 py-2 text-right font-semibold">P90</th>
                </tr>
              </thead>
              <tbody>
                {eda.map((item, index) => (
                  <tr key={`${item.osm_type}-${item.flow_scope}-${item.year_window}-${index}`} className="border-t border-line text-ink-2">
                    <td className="px-3 py-1.5">{osmTypeLabel(item.osm_type)}</td>
                    <td className="px-3 py-1.5">{flowLabel(item.flow_scope)}</td>
                    <td className="px-3 py-1.5 font-mono">{item.year_window}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular">{fmtInt(item.n_locations)}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular">{fmtInt(item.median)}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular">{fmtInt(item.p10)}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular">{fmtInt(item.p90)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}

      <details className="mt-4 rounded-xl border border-line bg-surface">
        <summary className="flex items-center justify-between px-4 py-3 text-sm font-semibold text-ink">
          Bảng dữ liệu ({fmtInt(rows.length)})
          <ChevronDown size={16} className="text-muted" aria-hidden="true" />
        </summary>
        <div className="max-h-[420px] overflow-auto border-t border-line">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-surface-2 text-[10px] uppercase tracking-[0.06em] text-muted">
              <tr>
                <th className="px-3 py-2 font-semibold">Mã điểm</th>
                <th className="px-3 py-2 font-semibold">Loại đường</th>
                <th className="px-3 py-2 font-semibold">AADT</th>
                <th className="px-3 py-2 font-semibold">Nguồn</th>
                <th className="px-3 py-2 font-semibold">Phạm vi</th>
                <th className="px-3 py-2 font-semibold">Cờ</th>
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, 300).map((row, index) => (
                <tr key={`${row.location_id}-${row.direction}-${index}`} className="border-t border-line text-ink-2">
                  <td className="px-3 py-1.5 font-mono">{row.location_id}</td>
                  <td className="px-3 py-1.5">{osmTypeLabel(row.osm_type)}</td>
                  <td className="px-3 py-1.5 font-mono tabular">{fmtInt(row.value)}</td>
                  <td className="px-3 py-1.5">{dataKindLabel(row.data_kind)}</td>
                  <td className="px-3 py-1.5">{flowLabel(row.flow_scope)}</td>
                  <td className="px-3 py-1.5">{row.quality_flags.map(flagLabel).join(', ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <p className="mt-3 text-xs leading-relaxed text-muted">
        Dữ liệu là lưu lượng trung bình ngày (xe/ngày), không phải mức ùn tắc. Giá trị thiếu không
        bao giờ bị thay bằng 0.
      </p>
    </div>
  )
}
