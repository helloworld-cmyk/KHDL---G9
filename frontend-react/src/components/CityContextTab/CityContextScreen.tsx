/**
 * TI-3.2 — Màn hình Bối cảnh thành phố
 *
 * Thay thế PlannedScreen cho route "context".
 * Design system: ScreenFrame (Screen/ScreenFrame.tsx), Tailwind, Recharts, Lucide.
 * Types: types/index.ts  |  Data: apiClient.cityContext() → services/apiClient.ts
 *
 * Quy tắc dữ liệu khuyết (openapi.json §3B.9):
 *   - Thẻ KPI + bảng: null/undefined → "Chưa có"
 *   - Biểu đồ: null/undefined → undefined (Recharts bỏ qua, connectNulls={false})
 */

import React, { useEffect, useState } from 'react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer, ReferenceLine
} from 'recharts';
import {
  AlertCircle, Info, TrendingUp, TrendingDown, Minus,
  Fuel, Car, Users, BarChart2, Wind, Activity
} from 'lucide-react';
import type { HealthResponse, FilterState, CityContext, ContextYear, TrafficIndexPoint, CityContextResult } from '../../types';
import { ScreenFrame } from '../Screen/ScreenFrame';
import { apiClient } from '../../services/apiClient';
import { isMissing } from '../../utils/formatters';

// ─── Constants ───────────────────────────────────────────────────────────────

const NA = 'Chưa có';

// ─── Fallback banner label ────────────────────────────────────────────────────

function fallbackLabel(reason: CityContextResult['fallbackReason']): string {
  switch (reason) {
    case 'mock_mode': return 'Đang dùng Mock Data';
    case 'api_503': return 'Không tải được dữ liệu bối cảnh — release chưa có city_context (503)';
    case 'timeout': return 'Không tải được dữ liệu bối cảnh — backend phản hồi chậm (timeout)';
    case 'network_error': return 'Không tải được dữ liệu bối cảnh — không kết nối được backend';
    default: return reason ? `Không tải được dữ liệu bối cảnh (${reason})` : 'Không tải được dữ liệu bối cảnh';
  }
}

// ─── Formatters (không import thêm, giữ nhẹ) ─────────────────────────────────

function fmtN(v: number | null | undefined, dec = 2, suffix = ''): string {
  if (isMissing(v)) return NA;
  return `${(v as number).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec })}${suffix}`;
}
function fmtI(v: number | null | undefined, suffix = ''): string {
  if (isMissing(v)) return NA;
  return `${Math.round(v as number).toLocaleString('en-US')}${suffix}`;
}
function fmtPop(v: number | null | undefined): string {
  if (isMissing(v)) return NA;
  const n = v as number;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)} tr`;
  return `${Math.round(n / 1_000).toLocaleString('en-US')} nghìn`;
}
function fmtGdp(v: number | null | undefined): string {
  if (isMissing(v)) return NA;
  const n = v as number;
  return n >= 1_000
    ? `${(n / 1_000).toFixed(1)} tỷ EUR`
    : `${Math.round(n).toLocaleString('en-US')} tr EUR`;
}
function deltaPct(prev: number | null | undefined, cur: number | null | undefined): number | null {
  if (isMissing(prev) || isMissing(cur) || (prev as number) === 0) return null;
  return ((cur as number) - (prev as number)) / Math.abs(prev as number) * 100;
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function DeltaBadge({ pct }: { pct: number | null }) {
  if (pct === null) return null;
  if (Math.abs(pct) < 0.05) return (
    <span className="ml-1 inline-flex items-center gap-0.5 text-[10px] text-slate-400">
      <Minus className="h-2.5 w-2.5" />0%
    </span>
  );
  const up = pct > 0;
  return (
    <span className={`ml-1 inline-flex items-center gap-0.5 text-[10px] font-medium ${up ? 'text-emerald-600' : 'text-red-500'}`}>
      {up ? <TrendingUp className="h-2.5 w-2.5" /> : <TrendingDown className="h-2.5 w-2.5" />}
      {up ? '+' : ''}{pct.toFixed(1)}%
    </span>
  );
}

function KpiCard({
  label, value, sub, icon, delta, accent = 'bg-blue-50 text-blue-600'
}: {
  label: string; value: string; sub?: string;
  icon: React.ReactNode; delta?: number | null; accent?: string;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium leading-snug text-slate-500">{label}</span>
        <span className={`flex h-7 w-7 items-center justify-center rounded-lg ${accent}`}>{icon}</span>
      </div>
      <div>
        <span className={`text-xl font-bold leading-tight ${value === NA ? 'text-slate-400' : 'text-slate-900'}`}>
          {value}
        </span>
        {delta !== undefined && <DeltaBadge pct={delta ?? null} />}
        {sub && <p className="mt-0.5 text-[10px] leading-snug text-slate-400">{sub}</p>}
      </div>
    </div>
  );
}

function FallbackBanner({ reason }: { reason: CityContextResult['fallbackReason'] }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
      <AlertCircle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-amber-500" />
      <span>{fallbackLabel(reason)}</span>
    </div>
  );
}

function Nuts3Badge() {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-semibold text-blue-700">
      <Info className="h-3 w-3" />
      Dân số thống kê ở cấp vùng NUTS3
    </span>
  );
}

// Tooltip tuỳ chỉnh — hiện "Chưa có" thay null
function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="min-w-[180px] rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-lg">
      <p className="mb-1 border-b border-slate-100 pb-1 font-semibold text-slate-700">Năm {label}</p>
      {payload.map((e: any) => (
        <div key={e.dataKey} className="flex items-center justify-between gap-3">
          <span className="flex items-center gap-1.5 text-slate-600">
            <span className="inline-block h-2 w-2 flex-shrink-0 rounded-full" style={{ backgroundColor: e.color }} />
            {e.name}
          </span>
          <span className="font-mono font-semibold text-slate-800">
            {e.value == null ? NA : (e.value as number).toLocaleString('en-US', { maximumFractionDigits: 2 })}
          </span>
        </div>
      ))}
    </div>
  );
}

// Ô bảng — hiện "Chưa có" khi null
function Td({ v, fmt }: { v: number | string | null | undefined; fmt: (x: any) => string }) {
  const miss = isMissing(v);
  return (
    <td className="whitespace-nowrap px-3 py-2 font-mono">
      {miss ? <span className="text-slate-400">{NA}</span> : fmt(v)}
    </td>
  );
}

// ─── Chart data builder ───────────────────────────────────────────────────────

interface ChartRow {
  year: number;
  ti?: number;          // undefined = không vẽ (null từ API)
  fuel?: number;
  cars1k?: number;
  popM?: number;        // triệu dân (NUTS3)
  gdp?: number;
  no2?: number;
}

// One series per (metric_type, flow_scope): the AADT series first, whole_road when there are several.
function pickTrafficIndex(ctx: CityContext | null) {
  const all = ctx?.traffic_index ?? [];
  const aadt = all.filter((s) => s.metric_type === 'AADT');
  const pool = aadt.length ? aadt : all;
  return pool.find((s) => s.flow_scope === 'whole_road') ?? pool[0] ?? null;
}

function buildChartRows(ctx: CityContext): ChartRow[] {
  const series = pickTrafficIndex(ctx);
  const tiMap = new Map<number, TrafficIndexPoint>();
  series?.points.forEach((p) => tiMap.set(p.year, p));

  const ctxMap = new Map<number, ContextYear>();
  ctx.years.forEach((y) => ctxMap.set(y.year, y));

  const allYears = Array.from(new Set([...ctxMap.keys(), ...tiMap.keys()])).sort((a, b) => a - b);

  return allYears.map((yr) => {
    const cy = ctxMap.get(yr);
    const ti = tiMap.get(yr);
    return {
      year: yr,
      // null → undefined: Recharts bỏ qua điểm, không vẽ thành 0
      ti: ti?.base_year_index ?? undefined,
      fuel: cy?.fuel_petrol_eur_l ?? undefined,
      cars1k: cy?.cars_per_1000 ?? undefined,
      popM: cy?.population != null ? +(cy.population / 1_000_000).toFixed(3) : undefined,
      gdp: cy?.gdp_meur ?? undefined,
      no2: cy?.no2_mean_ugm3 ?? undefined,
    };
  });
}

// ─── Main screen ──────────────────────────────────────────────────────────────

interface CityContextScreenProps {
  health: HealthResponse | null;
  filters: FilterState;
}

export const CityContextScreen: React.FC<CityContextScreenProps> = ({ health, filters }) => {
  const [result, setResult] = useState<CityContextResult | null>(null);
  const [loading, setLoading] = useState(true);

  // Re-fetch khi thành phố thay đổi (đồng bộ với state chung qua props.filters.city)
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setResult(null);
    apiClient.cityContext(filters.city).then((res) => {
      if (!alive) return;
      setResult(res);
      setLoading(false);
    });
    return () => { alive = false; };
  }, [filters.city]);

  // ── Derived ──
  const ctx = result?.data ?? null;
  const sortedYears = ctx ? [...ctx.years].sort((a, b) => b.year - a.year) : [];
  const latestYear = sortedYears[0] ?? null;
  const prevYear = sortedYears[1] ?? null;

  const tiSeries = pickTrafficIndex(ctx);
  const sortedTi = tiSeries
    ? [...tiSeries.points].sort((a, b) => b.year - a.year)
    : [];
  const latestTi = sortedTi[0] ?? null;
  const prevTi = sortedTi[1] ?? null;

  const chartRows = ctx ? buildChartRows(ctx) : [];

  // ── Render ──
  return (
    <ScreenFrame
      title="Bối cảnh thành phố"
      description="Chỉ số lưu lượng giao thông theo năm đặt cạnh giá nhiên liệu, số xe/1000 dân, dân số (NUTS3), GDP và NO₂ — dùng để đối chiếu QA."
      capability={{ health, name: 'context', label: 'Dữ liệu bối cảnh' }}
      actions={<Nuts3Badge />}
    >

      {/* Fallback banner — hiện nhẹ, không gây hoảng loạn */}
      {result?.usedFallback && (
        <FallbackBanner reason={result.fallbackReason} />
      )}

      {/* Loading skeleton */}
      {loading && (
        <div className="animate-pulse space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-24 rounded-xl bg-slate-100 border border-slate-200" />
            ))}
          </div>
          <div className="h-72 rounded-xl bg-slate-100 border border-slate-200" />
          <div className="h-56 rounded-xl bg-slate-100 border border-slate-200" />
          <div className="h-40 rounded-xl bg-slate-100 border border-slate-200" />
        </div>
      )}

      {/* Không có dữ liệu */}
      {!loading && !ctx && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-center text-sm text-amber-900">
          Không có dữ liệu bối cảnh cho thành phố <strong>{filters.city}</strong>.
        </div>
      )}

      {/* Nội dung chính */}
      {!loading && ctx && (
        <div className="space-y-5">

          {/* Thông tin NUTS */}
          {(ctx.nuts3 || ctx.nuts2) && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
              {ctx.nuts3 && <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-700">NUTS3: {ctx.nuts3}</span>}
              {ctx.nuts2 && <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-700">NUTS2: {ctx.nuts2}</span>}
              {ctx.uk_lad && <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-700">LAD: {ctx.uk_lad}</span>}
              <span className="text-slate-400">({ctx.country})</span>
            </div>
          )}

          {/* KPI Cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            <KpiCard
              label="Traffic Index (gốc 2019=100)"
              value={latestTi?.base_year_index != null ? fmtN(latestTi.base_year_index, 1) : NA}
              sub={latestTi?.year ? `Năm ${latestTi.year}` : undefined}
              delta={deltaPct(prevTi?.base_year_index, latestTi?.base_year_index)}
              icon={<Activity className="h-4 w-4" />}
              accent="bg-blue-50 text-blue-600"
            />
            <KpiCard
              label="Giá xăng danh nghĩa"
              value={latestYear?.fuel_petrol_eur_l != null ? fmtN(latestYear.fuel_petrol_eur_l, 2, ' EUR/l') : NA}
              sub={latestYear?.year ? `Năm ${latestYear.year}` : undefined}
              delta={deltaPct(prevYear?.fuel_petrol_eur_l, latestYear?.fuel_petrol_eur_l)}
              icon={<Fuel className="h-4 w-4" />}
              accent="bg-orange-50 text-orange-600"
            />
            <KpiCard
              label="Xe / 1000 dân"
              value={latestYear?.cars_per_1000 != null ? fmtI(latestYear.cars_per_1000) : NA}
              sub={latestYear?.vehicles_scope ? `Cấp: ${latestYear.vehicles_scope}` : undefined}
              delta={deltaPct(prevYear?.cars_per_1000, latestYear?.cars_per_1000)}
              icon={<Car className="h-4 w-4" />}
              accent="bg-violet-50 text-violet-600"
            />
            <KpiCard
              label="Dân số (NUTS3)"
              value={latestYear?.population != null ? fmtPop(latestYear.population) : NA}
              sub="Cấp vùng NUTS3"
              delta={deltaPct(prevYear?.population, latestYear?.population)}
              icon={<Users className="h-4 w-4" />}
              accent="bg-teal-50 text-teal-600"
            />
            <KpiCard
              label="GDP vùng"
              value={latestYear?.gdp_meur != null ? fmtGdp(latestYear.gdp_meur) : NA}
              sub={latestYear?.gdp_scope ? `Cấp: ${latestYear.gdp_scope}` : undefined}
              delta={deltaPct(prevYear?.gdp_meur, latestYear?.gdp_meur)}
              icon={<BarChart2 className="h-4 w-4" />}
              accent="bg-emerald-50 text-emerald-600"
            />
            <KpiCard
              label="NO₂ trung bình năm"
              value={latestYear?.no2_mean_ugm3 != null ? fmtN(latestYear.no2_mean_ugm3, 1, ' µg/m³') : NA}
              sub={latestYear?.no2_n_stations != null ? `${latestYear.no2_n_stations} trạm` : undefined}
              delta={deltaPct(prevYear?.no2_mean_ugm3, latestYear?.no2_mean_ugm3)}
              icon={<Wind className="h-4 w-4" />}
              accent="bg-red-50 text-red-500"
            />
          </div>

          {/* Biểu đồ 1: Traffic Index + Giá xăng */}
          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-2">
            <div>
              <h3 className="text-sm font-bold text-slate-800">Traffic Index & Giá xăng theo năm</h3>
              <p className="text-[11px] text-slate-400">
                Điểm khuyết không được vẽ thành 0 — đường tự ngắt tại vùng thiếu dữ liệu.
              </p>
            </div>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={chartRows} margin={{ top: 4, right: 24, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                <YAxis yAxisId="ti" orientation="left" tick={{ fontSize: 11 }}
                  label={{ value: 'TI (2019=100)', angle: -90, position: 'insideLeft', offset: 12, style: { fontSize: 10, fill: '#94a3b8' } }} />
                <YAxis yAxisId="fuel" orientation="right" tick={{ fontSize: 11 }}
                  label={{ value: 'EUR/l', angle: 90, position: 'insideRight', offset: 12, style: { fontSize: 10, fill: '#94a3b8' } }} />
                <Tooltip content={<ChartTooltip />} />
                <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine yAxisId="ti" y={100} stroke="#94a3b8" strokeDasharray="4 4"
                  label={{ value: 'Gốc 2019', fontSize: 10, fill: '#94a3b8', position: 'insideTopLeft' }} />
                <Line yAxisId="ti" type="monotone" dataKey="ti" name="Traffic Index" stroke="#2563eb" strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} connectNulls={false} />
                <Line yAxisId="fuel" type="monotone" dataKey="fuel" name="Xăng (EUR/l)" stroke="#f97316" strokeWidth={2} dot={{ r: 3 }} strokeDasharray="5 3" connectNulls={false} />
              </LineChart>
            </ResponsiveContainer>
          </section>

          {/* Biểu đồ 2: Xe/1000 dân · Dân số · NO2 */}
          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-2">
            <h3 className="text-sm font-bold text-slate-800">Xe/1000 dân · Dân số NUTS3 · NO₂ theo năm</h3>
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={chartRows} margin={{ top: 4, right: 24, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                <YAxis yAxisId="left" orientation="left" tick={{ fontSize: 11 }} />
                <YAxis yAxisId="no2" orientation="right" tick={{ fontSize: 11 }}
                  label={{ value: 'NO₂ µg/m³', angle: 90, position: 'insideRight', offset: 12, style: { fontSize: 10, fill: '#94a3b8' } }} />
                <Tooltip content={<ChartTooltip />} />
                <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                <Line yAxisId="left" type="monotone" dataKey="cars1k" name="Xe/1000 dân" stroke="#7c3aed" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} />
                <Line yAxisId="left" type="monotone" dataKey="popM" name="Dân số (tr, NUTS3)" stroke="#0d9488" strokeWidth={2} dot={{ r: 3 }} strokeDasharray="4 2" connectNulls={false} />
                <Line yAxisId="no2" type="monotone" dataKey="no2" name="NO₂ (µg/m³)" stroke="#ef4444" strokeWidth={2} dot={{ r: 3 }} strokeDasharray="2 2" connectNulls={false} />
              </LineChart>
            </ResponsiveContainer>
          </section>

          {/* Bảng chi tiết theo năm (QA) */}
          <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
              <div>
                <h3 className="text-sm font-bold text-slate-800">Bảng chi tiết theo năm</h3>
                <p className="text-[10px] text-slate-400">Phục vụ kiểm số QA — dân số ở cấp NUTS3</p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700">
                <Info className="h-3 w-3" />Dân số: NUTS3
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-xs">
                <thead className="border-b border-slate-200 bg-slate-50">
                  <tr>
                    {['Năm', 'TI (2019=100)', 'Xăng EUR/l', 'Diesel EUR/l', 'Xe/1000 dân',
                      'Dân số NUTS3', 'GDP (tr EUR)', 'GDP/người thực', 'NO₂ µg/m³', 'Trạm NO₂',
                      'Ngày mưa', 'Ngày tuyết', 'Nhiệt độ TB °C'
                    ].map((h) => (
                      <th key={h} className="whitespace-nowrap px-3 py-2 text-left text-[11px] font-semibold tracking-tight text-slate-600">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sortedYears.map((cy) => {
                    const tiPt = tiSeries?.points.find((p) => p.year === cy.year) ?? null;
                    return (
                      <tr key={cy.year} className="transition-colors hover:bg-slate-50">
                        <td className="px-3 py-2 font-semibold text-slate-700">{cy.year}</td>
                        <td className="px-3 py-2 font-mono">
                          {tiPt?.base_year_index != null
                            ? <span>{fmtN(tiPt.base_year_index, 1)}</span>
                            : <span className="text-slate-400">{NA}</span>}
                        </td>
                        <Td v={cy.fuel_petrol_eur_l} fmt={(v) => fmtN(v, 2)} />
                        <Td v={cy.fuel_diesel_eur_l} fmt={(v) => fmtN(v, 2)} />
                        <Td v={cy.cars_per_1000} fmt={(v) => fmtI(v)} />
                        <Td v={cy.population} fmt={fmtPop} />
                        <Td v={cy.gdp_meur} fmt={(v) => fmtI(v)} />
                        <Td v={cy.gdp_per_capita_real} fmt={(v) => fmtI(v)} />
                        <Td v={cy.no2_mean_ugm3} fmt={(v) => fmtN(v, 1)} />
                        <Td v={cy.no2_n_stations} fmt={(v) => fmtI(v)} />
                        <Td v={cy.rain_days_1mm} fmt={(v) => fmtI(v)} />
                        <Td v={cy.snow_days} fmt={(v) => fmtI(v)} />
                        <Td v={cy.temp_mean_c} fmt={(v) => fmtN(v, 1)} />
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Snapshot date */}
          {latestYear?.snapshot_date && (
            <p className="flex items-center gap-1 text-[10px] text-slate-400">
              <Info className="h-3 w-3" />
              Snapshot mới nhất: {latestYear.snapshot_date}
            </p>
          )}
        </div>
      )}
    </ScreenFrame>
  );
};
