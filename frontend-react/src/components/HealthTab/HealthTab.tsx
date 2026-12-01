import React, { useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';
import { Activity, ChevronRight, Loader2 } from 'lucide-react';
import type { CityMeta, FilterState, TrafficRow } from '../../types';
import { ApiError, apiClient } from '../../services/apiClient';
import { computeHealth, HealthRow } from '../../utils/healthStats';
import { fmtInt, fmtLogTick, fmtSignedPct } from '../../utils/formatters';
import { flagLabel, osmTypeLabel } from '../../utils/labels';

interface HealthTabProps {
  cityMeta: CityMeta;
  filters: FilterState;
  /** Tăng khi người dùng đổi Mock / bấm Làm mới để buộc tải lại hai năm. */
  refreshKey?: number;
  /** true khi được bọc trong ScreenFrame (LA-3.1): khung đã có tiêu đề, không lặp lại. */
  embedded?: boolean;
}

type Direction = 'all' | 'Tăng' | 'Giảm';

const PRIMARY = '#1f77b4';
const ACCENT = '#d97706';
const GRID = '#e2e8f0';
const MUTED = '#64748b';

const chartTooltip = {
  backgroundColor: '#0f172a',
  border: 'none',
  borderRadius: 8,
  color: '#f8fafc',
  fontSize: 12,
  padding: '8px 10px'
};

const flagsOf = (row: TrafficRow): string[] => {
  const raw = row.quality_flags;
  if (Array.isArray(raw)) return raw;
  if (typeof raw === 'string') {
    return raw
      .split(/[;,]/)
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [];
};

const Kpi: React.FC<{
  label: string;
  value: string;
  note?: string;
  tone?: 'accent' | 'good' | 'bad' | 'neutral';
}> = ({ label, value, note, tone = 'neutral' }) => {
  const bar: Record<string, string> = {
    accent: 'bg-amber-500',
    good: 'bg-emerald-500',
    bad: 'bg-rose-500',
    neutral: 'bg-slate-300'
  };
  return (
    <article className="relative overflow-hidden rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <span className={`absolute inset-x-0 top-0 h-[3px] ${bar[tone]}`} />
      <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">{label}</div>
      <div className="mt-1.5 font-mono text-2xl font-semibold leading-none text-slate-900 tabular-nums">
        {value}
      </div>
      {note && <div className="mt-1.5 text-xs leading-snug text-slate-400">{note}</div>}
    </article>
  );
};

const LoadingState: React.FC<{ label: string }> = ({ label }) => (
  <div className="flex items-center justify-center space-x-3 rounded-xl border border-slate-200 bg-white p-10 text-sm text-slate-500">
    <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
    <span>{label}</span>
  </div>
);

const EmptyState: React.FC<{ title: string; body: string }> = ({ title, body }) => (
  <div className="rounded-xl border border-slate-200 bg-white p-8 text-center">
    <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-slate-100">
      <Activity className="h-5 w-5 text-slate-400" />
    </div>
    <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
    <p className="mx-auto mt-1 max-w-xl text-sm leading-relaxed text-slate-500">{body}</p>
  </div>
);

const ErrorState: React.FC<{ message: string }> = ({ message }) => (
  <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
    <div className="font-bold">Không tải được dữ liệu hai năm</div>
    <p className="mt-1 text-xs leading-relaxed text-red-700">{message}</p>
  </div>
);

export const HealthTab: React.FC<HealthTabProps> = ({
  cityMeta,
  filters,
  refreshKey = 0,
  embedded = false
}) => {
  const { city, year, metric, flow, ml_only, limit } = filters;

  // Dữ liệu thật có thể thưa năm (Amsterdam chỉ có 2019 và 2025), nên "năm trước"
  // là năm gần nhất *có dữ liệu* nhỏ hơn năm đang chọn, không mặc định là year - 1.
  const availableYears = useMemo(() => {
    if (cityMeta.years && cityMeta.years.length > 0) {
      return [...cityMeta.years].sort((a, b) => a - b);
    }
    const fallback: number[] = [];
    for (let value = cityMeta.year_min; value <= cityMeta.year_max; value += 1) fallback.push(value);
    return fallback;
  }, [cityMeta.years, cityMeta.year_min, cityMeta.year_max]);

  const previousYear = useMemo(() => {
    const earlier = availableYears.filter((value) => value < year);
    return earlier.length > 0 ? earlier[earlier.length - 1] : null;
  }, [availableYears, year]);

  const [current, setCurrent] = useState<TrafficRow[]>([]);
  const [previous, setPrevious] = useState<TrafficRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [threshold, setThreshold] = useState(3.5);
  const [onlyFlagged, setOnlyFlagged] = useState(true);
  const [direction, setDirection] = useState<Direction>('all');
  const [hasFlag, setHasFlag] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    if (previousYear === null) {
      setCurrent([]);
      setPrevious([]);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    setSelected(null);

    const query = {
      city,
      metric_type: metric,
      flow_scope: flow,
      ml_only
    };

    Promise.all([
      apiClient.traffic({ ...query, year }, limit),
      apiClient.traffic({ ...query, year: previousYear }, limit)
    ])
      .then(([cur, prev]) => {
        if (cancelled) return;
        setCurrent(cur.rows);
        setPrevious(prev.rows);
      })
      .catch((reason: unknown) => {
        if (cancelled) return;
        setCurrent([]);
        setPrevious([]);
        setError(reason instanceof ApiError ? reason.message : 'Lỗi không xác định');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [city, year, metric, flow, ml_only, limit, previousYear, refreshKey]);

  const computed = useMemo(
    () => computeHealth(current, previous, threshold),
    [current, previous, threshold]
  );

  const kinds = useMemo(() => {
    const counts = new Map<string, number>();
    for (const row of current) counts.set(row.data_kind, (counts.get(row.data_kind) ?? 0) + 1);
    return { counts, total: current.length };
  }, [current]);

  const providerShare = kinds.total ? (kinds.counts.get('provider_estimated') ?? 0) / kinds.total : 0;
  const modelledShare = kinds.total ? (kinds.counts.get('modelled') ?? 0) / kinds.total : 0;

  const scatter = useMemo(() => {
    const rows = computed.rows.map((row) => ({
      ...row,
      x: Math.log10(row.prevValue),
      y: Math.log10(row.value)
    }));
    const normal = rows.filter((row) => !row.flagged);
    const flagged = rows.filter((row) => row.flagged);
    const xs = rows.map((row) => row.x);
    const ys = rows.map((row) => row.y);
    return {
      normal,
      flagged,
      xDomain: (xs.length ? [Math.floor(Math.min(...xs)), Math.ceil(Math.max(...xs))] : [1, 5]) as [
        number,
        number
      ],
      yDomain: (ys.length ? [Math.floor(Math.min(...ys)), Math.ceil(Math.max(...ys))] : [1, 5]) as [
        number,
        number
      ]
    };
  }, [computed.rows]);

  const filtered = useMemo(() => {
    let rows = computed.rows;
    if (onlyFlagged) rows = rows.filter((row) => row.flagged);
    if (direction !== 'all') rows = rows.filter((row) => row.signal === direction);
    if (hasFlag) rows = rows.filter((row) => flagsOf(row).length > 0);
    return [...rows].sort((a, b) => Math.abs(b.z) - Math.abs(a.z));
  }, [computed.rows, onlyFlagged, direction, hasFlag]);

  const top = useMemo(
    () =>
      [...computed.rows]
        .filter((row) => row.flagged)
        .sort((a, b) => Math.abs(b.z) - Math.abs(a.z))
        .slice(0, 6),
    [computed.rows]
  );

  const selectedRow = useMemo(
    () => computed.rows.find((row) => `${row.location_id}|${row.direction}` === selected) ?? null,
    [computed.rows, selected]
  );

  const flaggedShare = computed.rows.length
    ? (computed.flagged / computed.rows.length) * 100
    : Number.NaN;

  if (previousYear === null) {
    return (
      <div className="space-y-4">
        {!embedded && <SectionHeader />}
        <EmptyState
          title="Không có năm trước để so sánh"
          body={`${cityMeta.city} bắt đầu từ ${cityMeta.year_min}; hãy chọn năm lớn hơn để so sánh mức thay đổi của từng trạm.`}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {!embedded && <SectionHeader />}

      {loading ? (
        <LoadingState label="Đang so sánh hai năm…" />
      ) : error ? (
        <ErrorState message={error} />
      ) : computed.rows.length === 0 ? (
        <EmptyState
          title="Không ghép được hai năm"
          body={`Không có trạm nào xuất hiện ở cả ${previousYear} và ${year} với bộ lọc hiện tại. Thử đổi thành phố, năm, flow_scope hoặc bỏ "ml_label_ok only".`}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-xs">
            <label className="flex min-w-[280px] flex-1 items-center gap-3 text-sm text-slate-700">
              <span className="whitespace-nowrap text-xs font-semibold">Ngưỡng |z| để gắn cờ</span>
              <input
                type="range"
                min={2}
                max={5}
                step={0.25}
                value={threshold}
                onChange={(event) => setThreshold(Number(event.target.value))}
                className="h-1.5 flex-1 cursor-pointer accent-blue-600"
                aria-label="Ngưỡng z"
              />
              <span className="w-10 text-right font-mono text-xs text-slate-900">
                {threshold.toFixed(2)}
              </span>
            </label>
            {Number.isFinite(computed.scale) && (
              <span className="text-xs text-slate-400">
                scale = max(1,4826 × MAD, 0,03) ={' '}
                <b className="font-mono text-slate-600">{computed.scale.toFixed(3)}</b>
              </span>
            )}
          </div>

          {previousYear !== year - 1 && (
            <p className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-900">
              {cityMeta.city} không có dữ liệu năm {year - 1}; tab đang so sánh {previousYear} với {year}.
            </p>
          )}

          {(current.length >= limit || previous.length >= limit) && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Đã chạm giới hạn {fmtInt(limit)} bản ghi: danh sách trạm so sánh được có thể chưa đủ toàn
              thành phố.
            </p>
          )}

          {(providerShare > 0.2 || modelledShare > 0.2) && (
            <p className="text-xs text-slate-500">
              Lưu ý:{' '}
              {providerShare > 0.2 && (
                <>{((providerShare * 100) || 0).toFixed(0)}% là ước tính của nhà cung cấp</>
              )}
              {providerShare > 0.2 && modelledShare > 0.2 && ' và '}
              {modelledShare > 0.2 && (
                <>{((modelledShare * 100) || 0).toFixed(0)}% là số liệu mô hình</>
              )}{' '}
              — biến động có thể phản ánh cách ước tính, không chỉ giao thông thực tế.
            </p>
          )}

          <div className="grid grid-cols-2 gap-3.5 xl:grid-cols-4">
            <Kpi
              label="Trạm so sánh được"
              value={fmtInt(computed.rows.length)}
              note={`${previousYear} → ${year}`}
            />
            <Kpi
              label="Trạm cần kiểm tra"
              value={fmtInt(computed.flagged)}
              tone="accent"
              note={`|z| ≥ ${threshold.toFixed(2)}`}
            />
            <Kpi
              label="Tỷ lệ cần kiểm tra"
              value={`${flaggedShare.toFixed(1)}%`}
              tone={flaggedShare >= 10 ? 'bad' : 'good'}
              note="trong số trạm so sánh được"
            />
            <Kpi
              label="Thay đổi trung vị"
              value={fmtSignedPct(computed.medianPct)}
              note={`so với ${previousYear}`}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.6fr_1fr]">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-800">
                  AADT {previousYear} và {year}
                </h3>
                <span className="text-xs text-slate-400">thang log · hình thoi = cần kiểm tra</span>
              </div>
              <div className="h-[380px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={GRID} />
                    <XAxis
                      type="number"
                      dataKey="x"
                      name={`Năm ${previousYear}`}
                      domain={scatter.xDomain}
                      tickFormatter={(value) => fmtLogTick(Number(value))}
                      tick={{ fontSize: 11, fill: MUTED }}
                      axisLine={{ stroke: GRID }}
                      tickLine={false}
                    />
                    <YAxis
                      type="number"
                      dataKey="y"
                      name={`Năm ${year}`}
                      domain={scatter.yDomain}
                      tickFormatter={(value) => fmtLogTick(Number(value))}
                      tick={{ fontSize: 11, fill: MUTED }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={chartTooltip}
                      formatter={(value) => [fmtInt(10 ** Number(value)), 'AADT']}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Scatter
                      name="Ổn định"
                      data={scatter.normal}
                      fill={PRIMARY}
                      fillOpacity={0.45}
                      shape="circle"
                      isAnimationActive={false}
                    />
                    <Scatter
                      name="Cần kiểm tra"
                      data={scatter.flagged}
                      fill={ACCENT}
                      shape="diamond"
                      isAnimationActive={false}
                    />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="flex items-baseline justify-between">
                <h3 className="text-sm font-bold text-slate-800">Tín hiệu nổi bật</h3>
                <span className="text-xs text-slate-400">xếp theo |z|</span>
              </div>
              {top.length === 0 ? (
                <p className="mt-4 text-sm text-slate-500">
                  Không có trạm nào vượt ngưỡng ở bộ lọc hiện tại.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100">
                  {top.map((row) => (
                    <li
                      key={`${row.location_id}-${row.direction}`}
                      className="flex items-baseline justify-between gap-3 py-2 text-sm"
                    >
                      <span className="truncate text-slate-700">
                        {row.location_id} · {osmTypeLabel(row.osm_type)}
                      </span>
                      <span className="shrink-0 font-mono text-xs text-slate-400">
                        <span className={row.z > 0 ? 'text-rose-600' : 'text-blue-600'}>
                          {fmtSignedPct(row.pctChange)}
                        </span>{' '}
                        · z {row.z.toFixed(1)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-3 text-xs text-slate-400">{fmtInt(computed.flagged)} trạm cần kiểm tra</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <h3 className="text-sm font-bold text-slate-800">Danh sách trạm</h3>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={onlyFlagged}
                onChange={(event) => setOnlyFlagged(event.target.checked)}
                className="h-4 w-4 rounded border-slate-300 accent-blue-600"
              />
              Chỉ hiện trạm cần kiểm tra
            </label>
            <select
              value={direction}
              onChange={(event) => setDirection(event.target.value as Direction)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
              aria-label="Hướng thay đổi"
            >
              <option value="all">Mọi hướng</option>
              <option value="Tăng">Tăng</option>
              <option value="Giảm">Giảm</option>
            </select>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={hasFlag}
                onChange={(event) => setHasFlag(event.target.checked)}
                className="h-4 w-4 rounded border-slate-300 accent-blue-600"
              />
              Chỉ trạm có cờ chất lượng
            </label>
          </div>

          {filtered.length === 0 ? (
            <EmptyState
              title="Không có trạm phù hợp"
              body="Thử giảm ngưỡng |z|, bỏ lọc 'chỉ trạm cần kiểm tra' hoặc đổi hướng thay đổi."
            />
          ) : (
            <div className="max-h-[520px] overflow-auto rounded-xl border border-slate-200 bg-white shadow-xs">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-50 text-[10px] uppercase tracking-[0.06em] text-slate-500">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Trạm</th>
                    <th className="px-3 py-2 font-semibold">Loại đường</th>
                    <th className="px-3 py-2 text-right font-semibold">Kỳ trước</th>
                    <th className="px-3 py-2 text-right font-semibold">Kỳ này</th>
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
                    const key = `${row.location_id}|${row.direction}`;
                    const flags = flagsOf(row);
                    return (
                      <tr
                        key={key}
                        onClick={() => setSelected(key)}
                        className={`cursor-pointer border-t border-slate-100 transition hover:bg-blue-50 ${
                          selected === key ? 'bg-blue-50' : ''
                        }`}
                      >
                        <td className="px-3 py-1.5 font-mono text-slate-900">{row.location_id}</td>
                        <td className="px-3 py-1.5 text-slate-600">{osmTypeLabel(row.osm_type)}</td>
                        <td className="px-3 py-1.5 text-right font-mono tabular-nums">
                          {fmtInt(row.prevValue)}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono tabular-nums">
                          {fmtInt(row.value)}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono tabular-nums">
                          {fmtSignedPct(row.pctChange)}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono tabular-nums">
                          {row.z.toFixed(1)}
                        </td>
                        <td className="px-3 py-1.5 text-slate-600">{row.signal}</td>
                        <td className="px-3 py-1.5 text-slate-400">
                          {flags.map(flagLabel).join(', ') || '—'}
                        </td>
                        <td className="px-3 py-1.5 text-right">
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              setSelected(key);
                            }}
                            className="rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                            aria-label={`Xem chi tiết trạm ${row.location_id}`}
                          >
                            <ChevronRight size={14} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {filtered.length > 300 && (
            <p className="text-xs text-slate-400">
              Đang hiện 300 / {fmtInt(filtered.length)} trạm; thu hẹp bộ lọc để xem các trạm còn lại.
            </p>
          )}

          {selectedRow ? (
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-400">
                Chi tiết trạm
              </div>
              <div className="mt-1 font-mono text-lg text-slate-900">
                {selectedRow.location_id} · {osmTypeLabel(selectedRow.osm_type)}
              </div>
              <p className="mt-1 text-sm text-slate-600">
                Năm {previousYear} <b>{fmtInt(selectedRow.prevValue)}</b> → năm {year}{' '}
                <b>{fmtInt(selectedRow.value)}</b> xe/ngày ({fmtSignedPct(selectedRow.pctChange)},
                z-score {selectedRow.z.toFixed(1)}).
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {flagsOf(selectedRow).length ? (
                  flagsOf(selectedRow).map((flag) => (
                    <span
                      key={flag}
                      className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs text-slate-600"
                    >
                      {flagLabel(flag)}
                    </span>
                  ))
                ) : (
                  <span className="rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 text-xs text-emerald-700">
                    không có cờ
                  </span>
                )}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Chọn một dòng trong bảng để xem chi tiết trạm.</p>
          )}

          <details className="rounded-xl border border-slate-200 bg-white shadow-xs">
            <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-800">
              Cách tính và cách đọc
            </summary>
            <div className="space-y-2 border-t border-slate-100 px-4 py-3 text-sm leading-relaxed text-slate-600">
              <p>
                <b>Công thức.</b> Δlog = log(1 + AADT kỳ này) − log(1 + AADT kỳ trước), trong đó kỳ
                trước là năm có dữ liệu gần nhất trước năm đang chọn. Mỗi trạm được so với trung vị và
                MAD của Δlog trong cùng thành phố, cùng năm: z = (Δlog − median) / scale;
                scale = max(1,4826 × MAD, 0,03). Hệ số 1,4826 đổi MAD thành ước lượng độ lệch chuẩn,
                nên ngưỡng |z| ≥ 3,5 tương đương khoảng 3,5 độ lệch chuẩn bền vững. Sàn 0,03 giữ z không
                bùng nổ khi phần lớn Δlog = 0 do carried_forward.
              </p>
              <p>
                <b>Cờ chất lượng</b> được gắn trong bước kiểm toán dữ liệu: carried_forward (số liệu mang
                sang từ năm trước), same_value_copies (nhiều bản ghi cùng giá trị), station_moved (trạm có
                thể đã di chuyển), single_day_count_expanded (đếm một ngày rồi mở rộng),
                derived_from_neighbour (suy ra từ trạm lân cận).
              </p>
              <p>
                <b>Cách đọc.</b> Đây là danh sách cần kiểm tra, không phải kết luận trạm sai: biến động lớn
                có thể do thi công, thay đổi cách đếm, hoặc lỗi dữ liệu. AADT là lưu lượng trung bình ngày —
                không phải mức ùn tắc, và một trạm bất thường không suy ra được quan hệ nhân quả.
              </p>
            </div>
          </details>
        </>
      )}
    </div>
  );
};

const SectionHeader: React.FC = () => (
  <div className="border-b border-slate-200 pb-2">
    <h2 className="text-lg font-bold text-slate-900">Sức khỏe trạm</h2>
    <p className="mt-0.5 text-sm leading-relaxed text-slate-500">
      Trạm nào thay đổi bất thường so với chính thành phố? So sánh mức thay đổi của từng trạm với mức
      thay đổi điển hình của thành phố, kèm các cờ chất lượng.
    </p>
  </div>
);

export default HealthTab;
