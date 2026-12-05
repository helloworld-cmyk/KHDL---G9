import React, { useEffect, useMemo, useState } from 'react';
import { Loader2 } from 'lucide-react';
import type {
  CityMeta,
  FilterState,
  HealthResponse,
  MucTinCay,
  QualityCityReview,
  QualityStationFeature
} from '../../types';
import { ApiError, apiClient } from '../../services/apiClient';
import { capabilityOk, fmtInt } from '../../utils/formatters';
import { osmTypeLabel } from '../../utils/labels';
import {
  MUC_TIN_CAY_COLORS,
  MUC_TIN_CAY_LABELS,
  MUC_TIN_CAY_ORDER,
  qualityCounts,
  signalLabel,
  sortForReview,
  splitSignals
} from '../../utils/quality';
import { MapView } from '../MapTab/MapView';
import type { MapOverlay } from '../MapTab/MapView';
import { ScreenFrame } from '../Screen/ScreenFrame';

interface QualityScreenProps {
  health: HealthResponse | null;
  cityMeta: CityMeta;
  filters: FilterState;
  refreshKey: number;
}

const TABLE_LIMIT = 200;
// Thẻ KPI đi từ tốt tới xấu; "chưa đủ thông tin" để cuối vì không phải một mức tốt hơn.
const KPI_ORDER: MucTinCay[] = ['tin_cay', 'dung_duoc_co_ghi_chu', 'khong_nen_dung', 'chua_du_thong_tin'];

const pct = (n: number, total: number): string =>
  total > 0 ? `${((100 * n) / total).toFixed(1)}%` : '—';

const fmtZ = (z: number | null): string => (z === null || z === undefined ? '—' : z.toFixed(2));

const LevelBadge: React.FC<{ level: MucTinCay }> = ({ level }) => (
  <span
    className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold"
    style={{ backgroundColor: `${MUC_TIN_CAY_COLORS[level]}1f`, color: MUC_TIN_CAY_COLORS[level] }}
  >
    <span className="h-2 w-2 rounded-full" style={{ backgroundColor: MUC_TIN_CAY_COLORS[level] }} />
    {MUC_TIN_CAY_LABELS[level]}
  </span>
);

const Kpi: React.FC<{ label: string; value: string; note?: string; color?: string }> = ({
  label,
  value,
  note,
  color = '#cbd5e1'
}) => (
  <article className="relative overflow-hidden rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
    <span className="absolute inset-x-0 top-0 h-[3px]" style={{ backgroundColor: color }} />
    <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">{label}</div>
    <div className="mt-1.5 font-mono text-2xl font-semibold leading-none text-slate-900 tabular-nums">
      {value}
    </div>
    {note && <div className="mt-1.5 text-xs leading-snug text-slate-400">{note}</div>}
  </article>
);

const stationTooltip = (f: QualityStationFeature): string => {
  const p = f.properties;
  return (
    `<strong>${p.location_id}</strong> · ${osmTypeLabel(p.osm_type)}` +
    `<br/>${MUC_TIN_CAY_LABELS[p.muc_tin_cay] ?? p.muc_tin_cay}` +
    (p.can_kiem_tra ? ' · <strong>cần kiểm tra</strong>' : '') +
    (p.signals.length ? `<br/>Dấu hiệu: ${p.signals.map(signalLabel).join(', ')}` : '') +
    (p.yoy_robust_z !== null ? `<br/>z so với thành phố: ${fmtZ(p.yoy_robust_z)}` : '')
  );
};

/**
 * F5 "Rà soát chất lượng trạm" (7.1): hiện đúng kết quả của bước `station_review` trong release
 * (/quality/stations, /quality/cities), không tự tính lại trên trình duyệt.
 */
export const QualityScreen: React.FC<QualityScreenProps> = ({
  health,
  cityMeta,
  filters,
  refreshKey
}) => {
  const { city, year } = filters;
  const caps = health?.capabilities;
  const capabilityKnown = !!caps && 'quality' in caps;
  const capOk = !capabilityKnown || capabilityOk(caps, 'quality', false);

  const [stations, setStations] = useState<QualityStationFeature[] | null>(null);
  const [truncated, setTruncated] = useState(false);
  const [cityRow, setCityRow] = useState<QualityCityReview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState<MucTinCay | 'all'>('all');
  const [onlyCheck, setOnlyCheck] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    setStations(null);
    setCityRow(null);
    setSelectedId(null);
  }, [city, year]);

  useEffect(() => {
    if (!capOk) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    Promise.all([
      apiClient.qualityStations({ city, year }),
      apiClient.qualityCities(year).catch(() => [] as QualityCityReview[])
    ])
      .then(([res, cities]) => {
        if (cancelled) return;
        setStations(res.features);
        setTruncated(res.truncated);
        setCityRow(cities.find((row) => row.city === city && row.year === year) ?? null);
      })
      .catch((err: any) => {
        if (cancelled) return;
        setStations([]);
        setCityRow(null);
        setError(err instanceof ApiError ? err.message : err?.message || 'Không tải được kết quả F5');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [city, year, refreshKey, capOk]);

  const counts = useMemo(() => qualityCounts(stations ?? []), [stations]);
  const signalsChecked = useMemo(() => {
    const fromCity = splitSignals(cityRow?.signals_checked);
    if (fromCity.length) return fromCity;
    const seen = new Set<string>();
    for (const f of stations ?? []) f.properties.signals_checked.forEach((s) => seen.add(s));
    return [...seen];
  }, [cityRow, stations]);

  const filtered = useMemo(
    () =>
      (stations ?? []).filter(
        (f) =>
          (level === 'all' || f.properties.muc_tin_cay === level) &&
          (!onlyCheck || f.properties.can_kiem_tra)
      ),
    [stations, level, onlyCheck]
  );
  const tableRows = useMemo(() => sortForReview(filtered).slice(0, TABLE_LIMIT), [filtered]);

  const overlay = useMemo<MapOverlay>(() => {
    const points: NonNullable<MapOverlay['points']> = [];
    for (const f of filtered) {
      const p = f.properties;
      if (p.lon === null || p.lat === null) continue;
      const selected = selectedId === p.location_id;
      points.push({
        id: p.location_id,
        lat: Number(p.lat),
        lon: Number(p.lon),
        color: MUC_TIN_CAY_COLORS[p.muc_tin_cay] ?? '#64748b',
        radius: selected ? 9 : p.can_kiem_tra ? 7 : 5,
        stroke: selected || p.can_kiem_tra ? '#0f172a' : '#ffffff',
        weight: selected ? 2.5 : p.can_kiem_tra ? 2 : 1,
        tooltip: stationTooltip(f),
        onClick: () => setSelectedId(p.location_id)
      });
    }
    return { points };
  }, [filtered, selectedId]);

  const metricType = cityRow?.metric_type ?? stations?.[0]?.properties.metric_type ?? null;
  const empty = !loading && !error && stations !== null && stations.length === 0;

  return (
    <ScreenFrame
      code="F5"
      title="Rà soát chất lượng trạm"
      description="Mỗi trạm-năm được gắn một mức tin cậy theo các dấu hiệu kiểm được (độ phủ, đo trực tiếp, đổi vị trí, lệch năm trước…), và cờ cần kiểm tra khi dấu hiệu lặp lại trong 3 năm gần nhất."
      capability={{ health, name: 'quality', label: 'Dữ liệu F5' }}
    >
      {!capOk ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
          Release hiện tại chưa có artifact F5 (<code>station_review</code>, <code>city_review</code>).
        </div>
      ) : (
        <div className="space-y-5">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
              <div className="font-bold">Không tải được kết quả F5</div>
              <p className="mt-1 text-xs text-red-700">{error}</p>
            </div>
          )}

          {loading && stations === null && (
            <div className="flex items-center justify-center gap-3 rounded-xl border border-slate-200 bg-white p-10 text-sm text-slate-500">
              <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
              Đang tải kết quả F5…
            </div>
          )}

          {empty && (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              F5 không có trạm nào của {cityMeta.city ?? city} trong năm {year}.
            </div>
          )}

          {stations && stations.length > 0 && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
                <Kpi
                  label="Số trạm"
                  value={fmtInt(counts.total)}
                  note={metricType ? `Chỉ số ${metricType}, năm ${year}` : `Năm ${year}`}
                />
                {KPI_ORDER.map((key) => (
                    <Kpi
                      key={key}
                      label={MUC_TIN_CAY_LABELS[key]}
                      value={fmtInt(counts.byLevel[key])}
                      note={pct(counts.byLevel[key], counts.total)}
                      color={MUC_TIN_CAY_COLORS[key]}
                    />
                  ))}
                <Kpi
                  label="Cần kiểm tra"
                  value={fmtInt(counts.canKiemTra)}
                  note={pct(counts.canKiemTra, counts.total)}
                  color="#0f172a"
                />
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs leading-relaxed text-slate-600 shadow-xs">
                <span className="font-semibold text-slate-800">Dấu hiệu kiểm được ở thành phố này: </span>
                {signalsChecked.length ? signalsChecked.map(signalLabel).join(', ') : '—'}.{' '}
                {counts.byLevel.chua_du_thong_tin > 0 && (
                  <span>
                    "Chưa đủ thông tin" nghĩa là không kiểm được độ phủ lẫn biến động năm, hoặc là số
                    liệu mô hình; không có nghĩa là tin cậy.
                  </span>
                )}
                {truncated && <span> Chỉ tải {fmtInt(stations.length)} trạm đầu.</span>}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {(['all', ...MUC_TIN_CAY_ORDER] as Array<MucTinCay | 'all'>).map((key) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setLevel(key)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      level === key
                        ? 'border-blue-600 bg-blue-600 text-white'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {key === 'all' ? 'Tất cả' : MUC_TIN_CAY_LABELS[key]}
                  </button>
                ))}
                <label className="ml-2 flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={onlyCheck}
                    onChange={(e) => setOnlyCheck(e.target.checked)}
                  />
                  Chỉ trạm cần kiểm tra
                </label>
                <span className="ml-auto text-[11px] text-slate-500">
                  {fmtInt(filtered.length)} trạm khớp bộ lọc
                </span>
              </div>

              <MapView
                rows={[]}
                cityMeta={cityMeta}
                overlay={overlay}
                legend={
                  <div className="space-y-1 text-[11px] text-slate-700">
                    {MUC_TIN_CAY_ORDER.map((key) => (
                      <div key={key} className="flex items-center gap-2">
                        <span
                          className="h-3 w-3 rounded-full border border-white"
                          style={{ backgroundColor: MUC_TIN_CAY_COLORS[key] }}
                        />
                        {MUC_TIN_CAY_LABELS[key]}
                      </div>
                    ))}
                    <div className="flex items-center gap-2">
                      <span className="h-3 w-3 rounded-full border-2 border-slate-900 bg-white" />
                      Viền đậm: cần kiểm tra
                    </div>
                  </div>
                }
                minimalControls
                height={480}
              />

              <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
                  <h3 className="text-sm font-bold text-slate-800">Danh sách trạm</h3>
                  <span className="text-[11px] text-slate-500">
                    Hiện {fmtInt(tableRows.length)}/{fmtInt(filtered.length)} trạm; cần kiểm tra và
                    mức nặng hơn xếp trước
                  </span>
                </div>
                <div className="max-h-[520px] overflow-auto">
                  <table className="min-w-full text-xs">
                    <thead className="sticky top-0 bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Trạm</th>
                        <th className="px-3 py-2">Loại đường</th>
                        <th className="px-3 py-2">Mức tin cậy</th>
                        <th className="px-3 py-2">Cần kiểm tra</th>
                        <th className="px-3 py-2">Dấu hiệu</th>
                        <th className="px-3 py-2 text-right">z</th>
                        <th className="px-3 py-2 text-right">Tháng</th>
                        <th className="px-3 py-2">Lý do</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {tableRows.map((f) => {
                        const p = f.properties;
                        const selected = selectedId === p.location_id;
                        return (
                          <tr
                            key={`${p.location_id}|${p.metric_type}`}
                            onClick={() => setSelectedId(p.location_id)}
                            className={`cursor-pointer ${selected ? 'bg-blue-50' : 'hover:bg-slate-50'}`}
                          >
                            <td className="px-3 py-2 font-mono text-slate-800">{p.location_id}</td>
                            <td className="px-3 py-2 text-slate-600">{osmTypeLabel(p.osm_type)}</td>
                            <td className="px-3 py-2">
                              <LevelBadge level={p.muc_tin_cay} />
                            </td>
                            <td className="px-3 py-2 font-semibold text-slate-800">
                              {p.can_kiem_tra ? 'Có' : ''}
                            </td>
                            <td className="px-3 py-2 text-slate-600">
                              {p.signals.length ? p.signals.map(signalLabel).join(', ') : '—'}
                            </td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {fmtZ(p.yoy_robust_z)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {p.months_covered ?? '—'}
                            </td>
                            <td className="max-w-md px-3 py-2 text-slate-500">{p.ly_do ?? '—'}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </ScreenFrame>
  );
};
