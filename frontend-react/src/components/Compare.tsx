import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { City, TrafficRow } from '../lib/types'
import { getTraffic } from '../lib/api'
import { computeStats, commonMetrics, commonYears, distributionProfile, roadComparison } from '../lib/stats'
import { metricLabel } from '../lib/labels'
import { fmtCompact, fmtInt, fmtLogTick, fmtPct, fmtSignedPct } from '../lib/format'
import {
  ACCENT,
  ChartCard,
  EmptyState,
  ErrorNote,
  LINE,
  MUTED,
  Notice,
  PRIMARY,
  Section,
  Spinner,
  chartTooltip,
} from './ui'

interface CompareProps {
  cities: City[]
}

function pickPair(cities: City[]): [string, string] {
  const london = cities.find((city) => city.city === 'London')
  const madrid = cities.find((city) => city.city === 'Madrid')
  if (london && madrid && commonYears(london, madrid).length > 0) {
    return [london.city, madrid.city]
  }
  for (let i = 0; i < cities.length; i += 1) {
    for (let j = i + 1; j < cities.length; j += 1) {
      if (commonYears(cities[i], cities[j]).length > 0) {
        return [cities[i].city, cities[j].city]
      }
    }
  }
  return [cities[0]?.city ?? '', cities[1]?.city ?? '']
}

const relDelta = (a: number, b: number): number =>
  Number.isFinite(a) && a > 0 && Number.isFinite(b) ? (b / a - 1) * 100 : Number.NaN

const pointDelta = (a: number, b: number): number =>
  Number.isFinite(a) && Number.isFinite(b) ? (b - a) * 100 : Number.NaN

const signed = (value: number, suffix = '%'): string =>
  Number.isFinite(value) ? `${fmtSignedPct(value)}${suffix === '%' ? '' : ` ${suffix}`}` : '—'

export default function Compare({ cities }: CompareProps) {
  const [a, setA] = useState('London')
  const [b, setB] = useState('Madrid')
  const [year, setYear] = useState(2025)
  const [metric, setMetric] = useState('AADT')
  const [clean, setClean] = useState(true)
  const [data, setData] = useState<{ a: TrafficRow[]; b: TrafficRow[] } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const initialized = useRef(false)

  useEffect(() => {
    if (initialized.current || cities.length === 0) return
    initialized.current = true
    const [nextA, nextB] = pickPair(cities)
    setA(nextA)
    setB(nextB)
    const metaA = cities.find((city) => city.city === nextA)
    const metaB = cities.find((city) => city.city === nextB)
    const years = commonYears(metaA, metaB)
    setYear(years[0] ?? metaA?.year_max ?? 2025)
    const metrics = commonMetrics(metaA, metaB)
    setMetric(metrics.includes('AADT') ? 'AADT' : metrics[0] ?? 'AADT')
  }, [cities])

  const metaA = cities.find((city) => city.city === a)
  const metaB = cities.find((city) => city.city === b)
  const years = useMemo(() => commonYears(metaA, metaB), [metaA, metaB])
  const metrics = useMemo(() => commonMetrics(metaA, metaB), [metaA, metaB])

  useEffect(() => {
    if (years.length > 0 && !years.includes(year)) setYear(years[0])
  }, [years, year])

  useEffect(() => {
    if (metrics.length > 0 && !metrics.includes(metric)) {
      setMetric(metrics.includes('AADT') ? 'AADT' : metrics[0])
    }
  }, [metrics, metric])

  useEffect(() => {
    if (a === b && cities.length > 1) {
      const alternative = cities.find((city) => city.city !== a)
      if (alternative) setB(alternative.city)
    }
  }, [a, b, cities])

  useEffect(() => {
    if (!metaA || !metaB || !years.includes(year) || !metrics.includes(metric) || a === b) return
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    Promise.all([
      getTraffic({ city: a, year, metric, flow: '', clean }, 5000, controller.signal),
      getTraffic({ city: b, year, metric, flow: '', clean }, 5000, controller.signal),
    ])
      .then(([resultA, resultB]) => {
        if (controller.signal.aborted) return
        setData({ a: resultA.rows, b: resultB.rows })
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return
        setError(reason instanceof Error ? reason.message : 'Lỗi không xác định')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [a, b, year, metric, clean, metaA, metaB, years, metrics])

  const statsA = useMemo(() => computeStats(data?.a ?? []), [data])
  const statsB = useMemo(() => computeStats(data?.b ?? []), [data])
  const profile = useMemo(() => distributionProfile(data?.a ?? [], data?.b ?? []), [data])
  const roads = useMemo(() => roadComparison(data?.a ?? [], data?.b ?? [], 8), [data])
  const chartRoads = roads.slice(0, 6)

  const bOptions = cities.filter((city) => city.city !== a)

  const changeA = (value: string) => {
    setA(value)
    if (value === b) {
      const alternative = cities.find((city) => city.city !== value)
      if (alternative) setB(alternative.city)
    }
  }

  const rows = data
    ? [
        {
          label: 'Số điểm đo',
          a: fmtInt(statsA.n),
          b: fmtInt(statsB.n),
          delta: signed(relDelta(statsA.n, statsB.n)),
        },
        {
          label: 'Trung vị (xe/ngày)',
          a: fmtInt(statsA.median),
          b: fmtInt(statsB.median),
          delta: signed(relDelta(statsA.median, statsB.median)),
        },
        {
          label: 'Trung bình (xe/ngày)',
          a: fmtInt(statsA.mean),
          b: fmtInt(statsB.mean),
          delta: signed(relDelta(statsA.mean, statsB.mean)),
        },
        {
          label: 'P10 (xe/ngày)',
          a: fmtInt(statsA.p10),
          b: fmtInt(statsB.p10),
          delta: signed(relDelta(statsA.p10, statsB.p10)),
        },
        {
          label: 'P90 (xe/ngày)',
          a: fmtInt(statsA.p90),
          b: fmtInt(statsB.p90),
          delta: signed(relDelta(statsA.p90, statsB.p90)),
        },
        {
          label: 'Khớp OSM',
          a: fmtPct(statsA.osm),
          b: fmtPct(statsB.osm),
          delta: signed(pointDelta(statsA.osm, statsB.osm), 'điểm %'),
        },
        {
          label: 'Thiếu số làn',
          a: fmtPct(statsA.lanesMissing),
          b: fmtPct(statsB.lanesMissing),
          delta: signed(pointDelta(statsA.lanesMissing, statsB.lanesMissing), 'điểm %'),
        },
        ...(!clean
          ? [
              {
                label: 'Nhãn sạch',
                a: fmtPct(statsA.clean),
                b: fmtPct(statsB.clean),
                delta: signed(pointDelta(statsA.clean, statsB.clean), 'điểm %'),
              },
              {
                label: 'Dữ liệu ước tính / mô hình',
                a: fmtPct(statsA.estimated),
                b: fmtPct(statsB.estimated),
                delta: signed(pointDelta(statsA.estimated, statsB.estimated), 'điểm %'),
              },
            ]
          : []),
      ]
    : []

  return (
    <div>
      <Section
        title="So sánh thành phố"
        sub="Chọn hai thành phố và một năm; mục này độc lập với bộ lọc bên trái. Chỉ so sánh khi hai thành phố có cùng năm và cùng chỉ tiêu."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <label className="block">
          <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-muted">Thành phố A</span>
          <select
            value={a}
            onChange={(event) => changeA(event.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
          >
            {cities.map((city) => (
              <option key={city.city} value={city.city}>
                {city.city}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-muted">Thành phố B</span>
          <select
            value={b}
            onChange={(event) => setB(event.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
          >
            {bOptions.map((city) => (
              <option key={city.city} value={city.city}>
                {city.city}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-muted">Năm</span>
          <select
            value={year}
            onChange={(event) => setYear(Number(event.target.value))}
            className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
          >
            {years.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-muted">Chỉ tiêu</span>
          <select
            value={metric}
            onChange={(event) => setMetric(event.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
          >
            {metrics.map((value) => (
              <option key={value} value={value}>
                {metricLabel(value)}
              </option>
            ))}
          </select>
        </label>
      </div>

      <label className="mt-3 flex items-center gap-2 text-sm text-ink-2">
        <input
          type="checkbox"
          checked={clean}
          onChange={(event) => setClean(event.target.checked)}
          className="h-4 w-4 accent-blue-700"
        />
        Chỉ so sánh nhãn sạch
        <span className="text-xs text-muted">(bỏ dữ liệu ước tính/mô hình)</span>
      </label>

      {years.length === 0 ? (
        <div className="mt-4">
          <EmptyState
            title="Không có năm chung"
            body={`${a} và ${b} không có năm nào cùng dữ liệu. Hãy chọn cặp thành phố khác.`}
          />
        </div>
      ) : metrics.length === 0 ? (
        <div className="mt-4">
          <EmptyState title="Không có chỉ tiêu chung" body="Hai thành phố không có chỉ tiêu nào trùng nhau." />
        </div>
      ) : loading ? (
        <div className="mt-4">
          <Spinner label="Đang tải dữ liệu hai thành phố…" />
        </div>
      ) : error ? (
        <div className="mt-4">
          <ErrorNote message={error} />
        </div>
      ) : !data || data.a.length === 0 || data.b.length === 0 ? (
        <div className="mt-4">
          <EmptyState
            title="Không đủ dữ liệu để so sánh"
            body="Một trong hai thành phố không có điểm đo phù hợp. Thử bỏ chọn nhãn sạch hoặc đổi năm."
          />
        </div>
      ) : (
        <>
          <div className="mt-4 grid grid-cols-1 items-stretch gap-3 md:grid-cols-[1fr_auto_1fr]">
            <div className="rounded-xl border border-line border-t-4 border-t-primary bg-surface p-4">
              <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted">Thành phố A</div>
              <div className="mt-1 text-xl font-semibold text-ink">{a}</div>
              <div className="mt-1 text-xs text-muted">
                {fmtInt(statsA.n)} điểm đo · trung vị {fmtInt(statsA.median)} xe/ngày
              </div>
            </div>
            <div className="self-center px-1 text-center font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
              so với
            </div>
            <div className="rounded-xl border border-line border-t-4 border-t-accent bg-surface p-4">
              <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted">Thành phố B</div>
              <div className="mt-1 text-xl font-semibold text-ink">{b}</div>
              <div className="mt-1 text-xs text-muted">
                {fmtInt(statsB.n)} điểm đo · trung vị {fmtInt(statsB.median)} xe/ngày
              </div>
            </div>
          </div>

          <div className="mt-4 overflow-x-auto rounded-xl border border-line bg-surface">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead className="bg-surface-2 text-[10px] uppercase tracking-[0.08em] text-muted">
                <tr>
                  <th className="px-4 py-2.5 font-semibold">Chỉ số</th>
                  <th className="px-4 py-2.5 text-right font-semibold">{a}</th>
                  <th className="px-4 py-2.5 text-right font-semibold">{b}</th>
                  <th className="px-4 py-2.5 text-right font-semibold">Chênh</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.label} className="border-t border-line">
                    <td className="px-4 py-2 text-ink-2">{row.label}</td>
                    <td className="px-4 py-2 text-right font-mono text-primary tabular">{row.a}</td>
                    <td className="px-4 py-2 text-right font-mono text-accent-ink tabular">{row.b}</td>
                    <td className="px-4 py-2 text-right font-mono text-muted tabular">{row.delta}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {clean && (
            <p className="mt-2 text-xs text-muted">
              Đang chỉ dùng nhãn sạch: dữ liệu ước tính/mô hình đã bị loại. Bỏ chọn để xem cả phần dữ liệu đó.
            </p>
          )}
          {!clean && (statsA.estimated > 0.2 || statsB.estimated > 0.2) && (
            <div className="mt-3">
              <Notice tone="warn">
                Một trong hai thành phố có nhiều dữ liệu ước tính/mô hình; chênh lệch có thể phản ánh cách
                ước tính, không chỉ giao thông.
              </Notice>
            </div>
          )}

          <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-2">
            <ChartCard title="Phân bố lưu lượng" hint="% số điểm · thang log" height={320}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={profile} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={LINE} vertical={false} />
                  <XAxis
                    dataKey="x"
                    type="number"
                    domain={['dataMin', 'dataMax']}
                    tickFormatter={(value) => fmtLogTick(Number(value))}
                    tick={{ fontSize: 11, fill: MUTED }}
                    axisLine={{ stroke: LINE }}
                    tickLine={false}
                  />
                  <YAxis tick={{ fontSize: 11, fill: MUTED }} axisLine={false} tickLine={false} unit="%" />
                  <Tooltip
                    contentStyle={chartTooltip}
                    labelFormatter={(value) => `${fmtInt(10 ** Number(value))} xe/ngày`}
                    formatter={(value) => [`${Number(value).toFixed(1)}%`, '']}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="a" name={a} stroke={PRIMARY} strokeWidth={2.4} dot={false} />
                  <Line type="monotone" dataKey="b" name={b} stroke={ACCENT} strokeWidth={2.4} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>

            <ChartCard title="Trung vị theo loại đường" hint="chỉ loại có ≥5 điểm ở cả hai" height={320}>
              {chartRoads.length === 0 ? (
                <div className="flex h-full items-center">
                  <EmptyState title="Không đủ loại đường chung" body="Cần ít nhất 5 điểm mỗi loại ở cả hai thành phố." />
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartRoads} margin={{ top: 8, right: 8, left: -4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={LINE} vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 10, fill: MUTED }} axisLine={{ stroke: LINE }} tickLine={false} />
                    <YAxis tickFormatter={(value) => fmtCompact(Number(value))} tick={{ fontSize: 11, fill: MUTED }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={chartTooltip}
                      formatter={(value, name) => [fmtInt(Number(value)), name === 'medianA' ? a : b]}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="medianA" name={a} fill={PRIMARY} radius={[3, 3, 0, 0]} />
                    <Bar dataKey="medianB" name={b} fill={ACCENT} radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </ChartCard>
          </div>

          <details className="mt-4 rounded-xl border border-line bg-surface">
            <summary className="px-4 py-3 text-sm font-semibold text-ink">Chi tiết theo loại đường</summary>
            <div className="overflow-x-auto border-t border-line px-4 py-3">
              {roads.length === 0 ? (
                <p className="text-sm text-muted">Không có loại đường nào đủ 5 điểm ở cả hai thành phố.</p>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="text-[10px] uppercase tracking-[0.06em] text-muted">
                    <tr>
                      <th className="py-1.5 font-semibold">Loại đường</th>
                      <th className="py-1.5 text-right font-semibold">{a} · n</th>
                      <th className="py-1.5 text-right font-semibold">{a} · trung vị</th>
                      <th className="py-1.5 text-right font-semibold">{b} · n</th>
                      <th className="py-1.5 text-right font-semibold">{b} · trung vị</th>
                      <th className="py-1.5 text-right font-semibold">Chênh</th>
                    </tr>
                  </thead>
                  <tbody>
                    {roads.map((road) => (
                      <tr key={road.road} className="border-t border-line">
                        <td className="py-1.5 text-ink-2">{road.label}</td>
                        <td className="py-1.5 text-right font-mono tabular">{fmtInt(road.nA)}</td>
                        <td className="py-1.5 text-right font-mono tabular">{fmtInt(road.medianA)}</td>
                        <td className="py-1.5 text-right font-mono tabular">{fmtInt(road.nB)}</td>
                        <td className="py-1.5 text-right font-mono tabular">{fmtInt(road.medianB)}</td>
                        <td className="py-1.5 text-right font-mono tabular">{fmtSignedPct(road.delta)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </details>

          <p className="mt-3 text-xs leading-relaxed text-muted">
            Cùng năm và cùng chỉ tiêu; phạm vi đo gồm mọi flow_scope. Số điểm và cách thu thập khác nhau
            nên chênh lệch có thể phản ánh chương trình đếm, không chỉ giao thông. AADT là lưu lượng
            trung bình ngày, không phải mức ùn tắc.
          </p>
        </>
      )}
    </div>
  )
}
