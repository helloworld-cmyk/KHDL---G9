import { useEffect, useMemo, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { City, TrafficRow } from '../lib/types'
import { getTraffic } from '../lib/api'
import { computeHealth } from '../lib/stats'
import type { HealthRow } from '../lib/stats'
import { flagLabel, osmTypeLabel } from '../lib/labels'
import { fmtInt, fmtLogTick, fmtPct, fmtSignedPct } from '../lib/format'
import {
  ACCENT,
  ChartCard,
  EmptyState,
  ErrorNote,
  Kpi,
  KpiGrid,
  LINE,
  MUTED,
  PRIMARY,
  Section,
  Spinner,
  chartTooltip,
} from './ui'

interface HealthProps {
  cityMeta: City
  year: number
  metric: string
  flow: string
  clean: boolean
  limit: number
}

type Direction = 'all' | 'Tăng' | 'Giảm'

export default function Health({ cityMeta, year, metric, flow, clean, limit }: HealthProps) {
  const [current, setCurrent] = useState<TrafficRow[]>([])
  const [previous, setPrevious] = useState<TrafficRow[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [threshold, setThreshold] = useState(3.5)
  const [onlyFlagged, setOnlyFlagged] = useState(true)
  const [direction, setDirection] = useState<Direction>('all')
  const [hasFlag, setHasFlag] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)

  const hasPrevious = year > cityMeta.year_min

  useEffect(() => {
    if (!hasPrevious) {
      setCurrent([])
      setPrevious([])
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    setSelected(null)
    Promise.all([
      getTraffic({ city: cityMeta.city, year, metric, flow, clean }, limit, controller.signal),
      getTraffic({ city: cityMeta.city, year: year - 1, metric, flow, clean }, limit, controller.signal),
    ])
      .then(([cur, prev]) => {
        if (controller.signal.aborted) return
        setCurrent(cur.rows)
        setPrevious(prev.rows)
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return
        setError(reason instanceof Error ? reason.message : 'Lỗi không xác định')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [cityMeta.city, year, metric, flow, clean, limit, hasPrevious])

  const computed = useMemo(
    () => computeHealth(current, previous, threshold),
    [current, previous, threshold],
  )

  const kinds = useMemo(() => {
    const counts = new Map<string, number>()
    for (const row of current) counts.set(row.data_kind, (counts.get(row.data_kind) ?? 0) + 1)
    return { counts, total: current.length }
  }, [current])

  const providerShare = kinds.total ? (kinds.counts.get('provider_estimated') ?? 0) / kinds.total : 0
  const modelledShare = kinds.total ? (kinds.counts.get('modelled') ?? 0) / kinds.total : 0

  const scatter = useMemo(() => {
    const rows = computed.rows.map((row) => ({
      ...row,
      x: Math.log10(row.prevValue),
      y: Math.log10(row.value),
    }))
    const normal = rows.filter((row) => !row.flagged)
    const flagged = rows.filter((row) => row.flagged)
    const xs = rows.map((row) => row.x)
    const ys = rows.map((row) => row.y)
    return {
      normal,
      flagged,
      xDomain: xs.length ? [Math.floor(Math.min(...xs)), Math.ceil(Math.max(...xs))] : [1, 5],
      yDomain: ys.length ? [Math.floor(Math.min(...ys)), Math.ceil(Math.max(...ys))] : [1, 5],
    }
  }, [computed.rows])

  const filtered = useMemo(() => {
    let rows = computed.rows
    if (onlyFlagged) rows = rows.filter((row) => row.flagged)
    if (direction !== 'all') rows = rows.filter((row) => row.signal === direction)
    if (hasFlag) rows = rows.filter((row) => row.quality_flags.length > 0)
    return [...rows].sort((a, b) => Math.abs(b.z) - Math.abs(a.z))
  }, [computed.rows, onlyFlagged, direction, hasFlag])

  const top = useMemo(
    () => [...computed.rows].filter((row) => row.flagged).sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, 6),
    [computed.rows],
  )

  const selectedRow = useMemo(
    () => computed.rows.find((row) => `${row.location_id}|${row.direction}` === selected) ?? null,
    [computed.rows, selected],
  )

  if (!hasPrevious) {
    return (
      <div>
        <Section
          title="Sức khỏe trạm"
          sub="Trạm nào thay đổi bất thường so với chính thành phố? So sánh mức thay đổi của từng trạm với mức thay đổi điển hình của thành phố, kèm các cờ chất lượng."
        />
        <EmptyState
          title="Không có năm trước để so sánh"
          body={`${cityMeta.city} bắt đầu từ ${cityMeta.year_min}; hãy chọn năm lớn hơn.`}
        />
      </div>
    )
  }

  return (
    <div>
      <Section
        title="Sức khỏe trạm"
        sub="Trạm nào thay đổi bất thường so với chính thành phố? So sánh mức thay đổi của từng trạm với mức thay đổi điển hình của thành phố, kèm các cờ chất lượng."
      />

      {loading ? (
        <Spinner label="Đang so sánh hai năm…" />
      ) : error ? (
        <ErrorNote message={error} />
      ) : computed.rows.length === 0 ? (
        <EmptyState
          title="Không ghép được hai năm"
          body={`Không có trạm nào xuất hiện ở cả ${year - 1} và ${year} với bộ lọc hiện tại.`}
        />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-4 rounded-xl border border-line bg-surface px-4 py-3">
            <label className="flex min-w-[260px] flex-1 items-center gap-3 text-sm text-ink-2">
              Ngưỡng |z| để gắn cờ
              <input
                type="range"
                min={2}
                max={5}
                step={0.25}
                value={threshold}
                onChange={(event) => setThreshold(Number(event.target.value))}
                className="flex-1"
                aria-label="Ngưỡng z"
              />
              <span className="w-10 text-right font-mono text-xs text-ink">{threshold.toFixed(2)}</span>
            </label>
          </div>

          {(providerShare > 0.2 || modelledShare > 0.2) && (
            <p className="mb-3 text-xs text-muted">
              Lưu ý: {fmtPct(providerShare, 0)} là ước tính của nhà cung cấp
              {modelledShare > 0.2 ? ` và ${fmtPct(modelledShare, 0)} là số liệu mô hình` : ''} — biến động
              có thể phản ánh cách ước tính, không chỉ giao thông thực tế.
            </p>
          )}

          <KpiGrid>
            <Kpi label="Trạm so sánh được" value={fmtInt(computed.rows.length)} note={`${year - 1} → ${year}`} />
            <Kpi label="Trạm cần kiểm tra" value={fmtInt(computed.flagged)} tone="accent" note={`|z| ≥ ${threshold.toFixed(2)}`} />
            <Kpi
              label="Tỷ lệ cần kiểm tra"
              value={fmtPct(computed.flagged / computed.rows.length)}
              tone={computed.flagged / computed.rows.length >= 0.1 ? 'bad' : 'good'}
              note="trong số trạm so sánh được"
            />
            <Kpi label="Thay đổi trung vị" value={fmtSignedPct(computed.medianPct)} note="so với năm trước" />
          </KpiGrid>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[1.6fr_1fr]">
            <ChartCard title="AADT năm trước và năm nay" hint="thang log · hình thoi = cần kiểm tra" height={380}>
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={LINE} />
                  <XAxis
                    type="number"
                    dataKey="x"
                    name="Năm trước"
                    domain={scatter.xDomain}
                    tickFormatter={(value) => fmtLogTick(Number(value))}
                    tick={{ fontSize: 11, fill: MUTED }}
                    axisLine={{ stroke: LINE }}
                    tickLine={false}
                  />
                  <YAxis
                    type="number"
                    dataKey="y"
                    name="Năm nay"
                    domain={scatter.yDomain}
                    tickFormatter={(value) => fmtLogTick(Number(value))}
                    tick={{ fontSize: 11, fill: MUTED }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={chartTooltip}
                    formatter={(value, name) => [fmtInt(10 ** Number(value)), String(name)]}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Scatter name="Ổn định" data={scatter.normal} fill={PRIMARY} fillOpacity={0.45} shape="circle" />
                  <Scatter name="Cần kiểm tra" data={scatter.flagged} fill={ACCENT} shape="diamond" />
                </ScatterChart>
              </ResponsiveContainer>
            </ChartCard>

            <div className="rounded-xl border border-line bg-surface p-4">
              <div className="flex items-baseline justify-between">
                <h3 className="text-sm font-semibold text-ink">Tín hiệu nổi bật</h3>
                <span className="text-xs text-muted">xếp theo |z|</span>
              </div>
              {top.length === 0 ? (
                <p className="mt-4 text-sm text-muted">Không có trạm nào vượt ngưỡng ở bộ lọc hiện tại.</p>
              ) : (
                <ul className="mt-3 divide-y divide-line">
                  {top.map((row) => (
                    <li key={`${row.location_id}-${row.direction}`} className="flex items-baseline justify-between gap-3 py-2 text-sm">
                      <span className="truncate text-ink-2">
                        {row.location_id} · {osmTypeLabel(row.osm_type)}
                      </span>
                      <span className="shrink-0 font-mono text-xs text-muted">
                        <span className={row.z > 0 ? 'text-bad' : 'text-primary'}>
                          {fmtSignedPct(row.pctChange)}
                        </span>{' '}
                        · z {row.z.toFixed(1)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-3 text-xs text-muted">{fmtInt(computed.flagged)} trạm cần kiểm tra</p>
            </div>
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-3">
            <h3 className="text-sm font-semibold text-ink">Danh sách trạm</h3>
            <label className="flex items-center gap-2 text-sm text-ink-2">
              <input
                type="checkbox"
                checked={onlyFlagged}
                onChange={(event) => setOnlyFlagged(event.target.checked)}
                className="h-4 w-4 accent-blue-700"
              />
              Chỉ hiện trạm cần kiểm tra
            </label>
            <select
              value={direction}
              onChange={(event) => setDirection(event.target.value as Direction)}
              className="rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink-2"
              aria-label="Hướng thay đổi"
            >
              <option value="all">Mọi hướng</option>
              <option value="Tăng">Tăng</option>
              <option value="Giảm">Giảm</option>
            </select>
            <label className="flex items-center gap-2 text-sm text-ink-2">
              <input
                type="checkbox"
                checked={hasFlag}
                onChange={(event) => setHasFlag(event.target.checked)}
                className="h-4 w-4 accent-blue-700"
              />
              Chỉ trạm có cờ chất lượng
            </label>
          </div>

          {filtered.length === 0 ? (
            <div className="mt-3">
              <EmptyState
                title="Không có trạm phù hợp"
                body="Thử giảm ngưỡng |z|, bỏ lọc 'chỉ trạm cần kiểm tra' hoặc đổi hướng thay đổi."
              />
            </div>
          ) : (
            <div className="mt-3 max-h-[520px] overflow-auto rounded-xl border border-line bg-surface">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-surface-2 text-[10px] uppercase tracking-[0.06em] text-muted">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Trạm</th>
                    <th className="px-3 py-2 font-semibold">Loại đường</th>
                    <th className="px-3 py-2 text-right font-semibold">Năm trước</th>
                    <th className="px-3 py-2 text-right font-semibold">Năm nay</th>
                    <th className="px-3 py-2 text-right font-semibold">Δ %</th>
                    <th className="px-3 py-2 text-right font-semibold">z-score</th>
                    <th className="px-3 py-2 font-semibold">Tín hiệu</th>
                    <th className="px-3 py-2 font-semibold">Cờ chất lượng</th>
                    <th className="px-3 py-2 text-right font-semibold">
                      <span className="sr-only">Chi tiết</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.slice(0, 300).map((row: HealthRow) => {
                    const key = `${row.location_id}|${row.direction}`
                    return (
                      <tr
                        key={key}
                        onClick={() => setSelected(key)}
                        className={`cursor-pointer border-t border-line transition hover:bg-primary-50 ${
                          selected === key ? 'bg-primary-50' : ''
                        }`}
                      >
                        <td className="px-3 py-1.5 font-mono text-ink">{row.location_id}</td>
                        <td className="px-3 py-1.5 text-ink-2">{osmTypeLabel(row.osm_type)}</td>
                        <td className="px-3 py-1.5 text-right font-mono tabular">{fmtInt(row.prevValue)}</td>
                        <td className="px-3 py-1.5 text-right font-mono tabular">{fmtInt(row.value)}</td>
                        <td className="px-3 py-1.5 text-right font-mono tabular">{fmtSignedPct(row.pctChange)}</td>
                        <td className="px-3 py-1.5 text-right font-mono tabular">{row.z.toFixed(1)}</td>
                        <td className="px-3 py-1.5 text-ink-2">{row.signal}</td>
                        <td className="px-3 py-1.5 text-muted">
                          {row.quality_flags.map(flagLabel).join(', ') || '—'}
                        </td>
                        <td className="px-3 py-1.5 text-right">
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation()
                              setSelected(key)
                            }}
                            className="rounded-md p-1 text-muted transition hover:bg-surface-2 hover:text-ink"
                            aria-label={`Xem chi tiết trạm ${row.location_id}`}
                          >
                            <ChevronRight size={14} />
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {selectedRow ? (
            <div className="mt-3 rounded-xl border border-line bg-surface p-4">
              <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-muted">Chi tiết trạm</div>
              <div className="mt-1 font-mono text-lg text-ink">
                {selectedRow.location_id} · {osmTypeLabel(selectedRow.osm_type)}
              </div>
              <p className="mt-1 text-sm text-ink-2">
                Năm trước <b>{fmtInt(selectedRow.prevValue)}</b> → năm nay <b>{fmtInt(selectedRow.value)}</b>{' '}
                xe/ngày ({fmtSignedPct(selectedRow.pctChange)}, z-score {selectedRow.z.toFixed(1)}).
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {selectedRow.quality_flags.length ? (
                  selectedRow.quality_flags.map((flag) => (
                    <span key={flag} className="rounded-full border border-line bg-surface-2 px-2.5 py-0.5 text-xs text-ink-2">
                      {flagLabel(flag)}
                    </span>
                  ))
                ) : (
                  <span className="rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 text-xs text-good">
                    không có cờ
                  </span>
                )}
              </div>
            </div>
          ) : (
            <p className="mt-2 text-xs text-muted">Chọn một dòng trong bảng để xem chi tiết trạm.</p>
          )}

          <details className="mt-4 rounded-xl border border-line bg-surface">
            <summary className="px-4 py-3 text-sm font-semibold text-ink">Cách tính và cách đọc</summary>
            <div className="space-y-2 border-t border-line px-4 py-3 text-sm leading-relaxed text-ink-2">
              <p>
                <b>Công thức.</b> Δlog = log(1 + AADT năm nay) − log(1 + AADT năm trước). Mỗi trạm được so với
                trung vị và MAD của Δlog trong cùng thành phố, cùng năm: z = (Δlog − median) / scale;
                scale = max(0,6745 × MAD, 0,03). Sàn 0,03 giữ z không bùng nổ khi phần lớn Δlog = 0 do
                carried_forward. |z| ≥ ngưỡng thì gắn cờ.
              </p>
              <p>
                <b>Cờ chất lượng</b> được gắn trong bước kiểm toán dữ liệu: carried_forward (số liệu mang sang
                từ năm trước), same_value_copies (nhiều bản ghi cùng giá trị), station_moved (trạm có thể đã di
                chuyển), single_day_count_expanded (đếm một ngày rồi mở rộng), derived_from_neighbour (suy ra
                từ trạm lân cận).
              </p>
              <p>
                <b>Cách đọc.</b> Đây là danh sách cần kiểm tra, không phải kết luận trạm sai: biến động lớn có
                thể do thi công, thay đổi đếm, hoặc lỗi dữ liệu. AADT là lưu lượng trung bình ngày — không
                phải ùn tắc, và một trạm bất thường không suy ra được quan hệ nhân quả.
              </p>
            </div>
          </details>
        </>
      )}
    </div>
  )
}
