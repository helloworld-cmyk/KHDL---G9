import React, { useState, useEffect, useCallback, useRef } from 'react';
import { CityMeta, FilterState, HealthResponse, TrafficRow, EdaItem, TemporalItem } from './types';
import { apiClient, getUseMock, setUseMock, ApiError } from './services/apiClient';
import { DATA_KIND_WARNINGS, QUALITY_FLAG_WARNINGS, CITY_WARNINGS, EXPECTED_UNIT, ERR_HINT } from './config';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';
import { KpiCards } from './components/OverviewTab/KpiCards';
import { ChartsSection } from './components/OverviewTab/ChartsSection';
import { EdaStatsTable } from './components/OverviewTab/EdaStatsTable';
import { TemporalTrends } from './components/OverviewTab/TemporalTrends';
import { RawDataTable } from './components/OverviewTab/RawDataTable';
import { DataDiagnostics } from './components/OverviewTab/DataDiagnostics';
import { MapView } from './components/MapTab/MapView';
import { PointDetailModal } from './components/MapTab/PointDetailModal';
import { PredictionForm } from './components/PredictionTab/PredictionForm';
import { PipelineStatus } from './components/PipelineTab/PipelineStatus';
import { QualityScreen } from './components/HealthTab/QualityScreen';
import { BottleneckScreen } from './components/BottleneckTab/BottleneckScreen';
import { PlannedScreen } from './components/Screen/PlannedScreen';
import { RouteId, ROUTES, RouteIcon, RouteDef } from './utils/routing';
import { useHashRoute } from './utils/useHashRoute';
import {
  Activity,
  BarChart3,
  Building2,
  Gauge,
  Map,
  MapPin,
  Sparkles,
  Workflow,
  AlertTriangle,
  RotateCcw
} from 'lucide-react';

// Hàm thuần: giữ thành phố đang chọn nếu còn dữ liệu (n_locations > 0).
// Chỉ khi không có mới chọn mặc định: ưu tiên thành phố có "observed" trong data_kinds
// (data_kinds là danh sách loại dữ liệu xếp theo chữ cái, KHÔNG theo năm), nhiều điểm đo nhất.
const byLocationsDesc = (a: CityMeta, b: CityMeta) => (b.n_locations ?? 0) - (a.n_locations ?? 0);

const pickCity = (list: CityMeta[], preferred?: string | null): CityMeta | undefined => {
  const hasData = list.filter((c) => (c.n_locations ?? 0) > 0);

  // 1. Giữ thành phố đang chọn
  const kept = hasData.find((c) => c.city === preferred);
  if (kept) return kept;

  // 2. Mặc định: có "observed", nhiều điểm đo nhất
  const observed = hasData
    .filter((c) => Array.isArray(c.data_kinds) && c.data_kinds.includes('observed'))
    .sort(byLocationsDesc)[0];
  if (observed) return observed;

  // 3. Không có observed: thành phố nhiều điểm đo nhất
  // 4. Cuối cùng: phần tử đầu danh sách
  return [...hasData].sort(byLocationsDesc)[0] ?? list[0];
};

const cityToFilters = (c: CityMeta) => ({
  city: c.city,
  year: c.year_max,
  metric: c.metric_types[0] || 'AADT',
});

const ROUTE_ICONS: Record<RouteIcon, React.ComponentType<{ className?: string }>> = {
  bar: BarChart3,
  map: Map,
  activity: Activity,
  sparkles: Sparkles,
  workflow: Workflow,
  city: Building2,
  gauge: Gauge,
  pin: MapPin
};

const NavButton: React.FC<{
  def: RouteDef;
  active: boolean;
  onSelect: (id: RouteId) => void;
}> = ({ def, active, onSelect }) => {
  const Icon = ROUTE_ICONS[def.icon];
  return (
    <button
      onClick={() => onSelect(def.id)}
      aria-current={active ? 'page' : undefined}
      className={`flex flex-shrink-0 items-center space-x-2 border-b-2 px-3 py-3 text-xs font-semibold transition sm:px-4 sm:text-sm ${active
        ? 'border-blue-600 text-blue-600'
        : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700'
        }`}
    >
      <Icon className="h-4 w-4" />
      <span>{def.label}</span>
      {def.code && (
        <span
          className={`rounded px-1 font-mono text-[10px] ${active ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-500'
            }`}
        >
          {def.code}
        </span>
      )}
    </button>
  );
};

export const App: React.FC = () => {
  const [useMock, setUseMockState] = useState<boolean>(getUseMock());
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [cities, setCities] = useState<CityMeta[]>([]);
  const { route, navigate } = useHashRoute();

  const [filters, setFilters] = useState<FilterState>({
    city: 'London',
    year: 2024,
    metric: 'AADT',
    flow: null,
    ml_only: false,
    show_points: true,
    show_cluster: false,
    show_lisa: false,
    show_graph: false,
    show_network: false,
    limit: 5000
  });

  const [trafficRows, setTrafficRows] = useState<TrafficRow[]>([]);
  const [trafficUnit, setTrafficUnit] = useState<string>(EXPECTED_UNIT);
  const [edaData, setEdaData] = useState<EdaItem[] | null>(null);
  const [temporalData, setTemporalData] = useState<TemporalItem[] | null>(null);
  const [notes, setNotes] = useState<{ eda?: [string, string]; temporal?: [string, string] }>({});

  const [isLoadingMeta, setIsLoadingMeta] = useState(true);
  const [isLoadingData, setIsLoadingData] = useState(false);
  const [initError, setInitError] = useState<ApiError | null>(null);
  const [dataError, setDataError] = useState<ApiError | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<TrafficRow | null>(null);
  // Tăng mỗi lần đổi Mock / Làm mới để màn hình mở rộng tự tải lại.
  const [refreshKey, setRefreshKey] = useState(0);

  // Toggle Mock mode
  const handleToggleMock = () => {
    const next = !useMock;
    setUseMock(next);
    setUseMockState(next);
    apiClient.clearCache();
    setRefreshKey((key) => key + 1);
  };

  // 1. Initial Load: health & cities
  // Trả về danh sách thành phố MỚI (hoặc null nếu lỗi) để caller dùng ngay, không phụ thuộc state cũ
  const loadMetadata = useCallback(async (keepFilters = false): Promise<CityMeta[] | null> => {
    setIsLoadingMeta(true);
    setInitError(null);
    try {
      const h = await apiClient.health(); // health() đã tự cập nhật fingerprint
      setHealth(h);
      const c = await apiClient.cities();
      setCities(c);

      if (!keepFilters) {
        const sel = pickCity(c);
        if (sel) setFilters((prev) => ({ ...prev, ...cityToFilters(sel) }));
      }
      return c;
    } catch (err: any) {
      const apiErr = err instanceof ApiError ? err : new ApiError('connection', err.message || 'Lỗi kết nối');
      setInitError(apiErr);
      return null;
    } finally {
      setIsLoadingMeta(false);
    }
  }, []);

  useEffect(() => {
    loadMetadata();
  }, [loadMetadata, useMock]);

  // 2. Load traffic, eda, temporal data when filters change
  const loadSeq = useRef(0);
  const loadData = useCallback(async () => {
    if (cities.length === 0) return;
    const seq = ++loadSeq.current;
    const isStale = () => seq !== loadSeq.current; // bỏ qua response của request cũ
    setIsLoadingData(true);
    setDataError(null);

    const fPayload = {
      city: filters.city,
      year: filters.year,
      metric_type: filters.metric,
      flow_scope: filters.flow,
      ml_only: filters.ml_only
    };

    try {
      const { rows, meta } = await apiClient.traffic(fPayload, filters.limit);
      if (isStale()) return;
      setTrafficRows(rows);
      setTrafficUnit(meta.unit || EXPECTED_UNIT);

      const newNotes: { eda?: [string, string]; temporal?: [string, string] } = {};

      // Load EDA
      try {
        const eda = await apiClient.eda(fPayload);
        if (isStale()) return;
        setEdaData(eda);
      } catch (e: any) {
        if (isStale()) return;
        setEdaData(null);
        newNotes.eda = [e.code || 'error', e.message || '503 artifact_unavailable'];
      }

      // Load Temporal
      try {
        const temp = await apiClient.temporal(fPayload);
        if (isStale()) return;
        setTemporalData(temp);
      } catch (e: any) {
        if (isStale()) return;
        setTemporalData(null);
        newNotes.temporal = [e.code || 'error', e.message || '503 artifact_unavailable'];
      }

      if (isStale()) return;
      setNotes(newNotes);
    } catch (err: any) {
      if (isStale()) return;
      const apiErr = err instanceof ApiError ? err : new ApiError('internal_error', err.message || 'Lỗi tải dữ liệu');
      setDataError(apiErr);
      setTrafficRows([]);
    } finally {
      if (!isStale()) setIsLoadingData(false);
    }
  }, [cities.length, filters]);

  useEffect(() => {
    if (cities.length > 0) {
      loadData();
    }
  }, [loadData]);

  const handleResetFilters = useCallback((city: string | null = null) => {
    const preferred = typeof city === 'string' ? city : filters.city; // chống trường hợp bị truyền event
    const sel = pickCity(cities, preferred);
    if (!sel) return;

    setFilters({
      ...cityToFilters(sel),
      flow: null,
      ml_only: false,
      show_points: true,
      show_cluster: false,
      show_lisa: false,
      show_graph: false,
      show_network: false,
      limit: 5000
    });
  }, [cities, filters.city]);

  const handleHardRefresh = useCallback(async (city?: string | null) => {
    const preferred = typeof city === 'string' ? city : filters.city;

    apiClient.clearCache();                    // bỏ cache
    const fresh = await loadMetadata(true);    // health + fingerprint + danh sách thành phố MỚI
    if (!fresh) return;

    // Dùng danh sách mới (không dùng `cities` cũ trong closure).
    // Chỉ cập nhật city/year/metric, giữ các bộ lọc khác. setFilters luôn tạo object mới
    // nên effect của loadData sẽ tự gọi lại API với cache đã xóa.
    const sel = pickCity(fresh, preferred);
    setFilters((prev) => (sel ? { ...prev, ...cityToFilters(sel) } : { ...prev }));
    setRefreshKey((key) => key + 1);           // màn hình mở rộng tải lại
  }, [loadMetadata, filters.city]);

  const currentCityMeta = cities.find((c) => c.city === filters.city) || cities[0];

  // Các màn hình dùng traffic_rows/EDA của bộ lọc chung (2 màn hình đầu).
  const isTrafficScreen = route === 'overview' || route === 'map';

  // Warning messages for Tab 1
  const warningsList: string[] = [];
  if (currentCityMeta) {
    const cWarn = currentCityMeta.warning || CITY_WARNINGS[filters.city];
    if (cWarn) warningsList.push(cWarn);

    for (const [k, msg] of Object.entries(DATA_KIND_WARNINGS)) {
      if (trafficRows.some((r) => r.data_kind === k)) {
        warningsList.push(msg);
      }
    }

    const allFlags = new Set<string>();
    for (const r of trafficRows) {
      if (Array.isArray(r.quality_flags)) {
        r.quality_flags.forEach((f) => allFlags.add(f));
      }
    }
    for (const [k, msg] of Object.entries(QUALITY_FLAG_WARNINGS)) {
      if (allFlags.has(k)) {
        warningsList.push(msg);
      }
    }
  }

  const baseRoutes = ROUTES.filter((r) => r.group === 'base');
  const planningRoutes = ROUTES.filter((r) => r.group === 'planning');

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      <Header
        health={health}
        useMock={useMock}
        onToggleMock={handleToggleMock}
        onRefresh={handleHardRefresh}
        isLoading={isLoadingMeta || isLoadingData}
      />

      {/* Main Connection Error Fallback */}
      {initError && (
        <div className="p-6 max-w-3xl mx-auto w-full">
          <div className="bg-red-50 border border-red-200 text-red-900 p-6 rounded-xl space-y-4">
            <div className="flex items-center space-x-3">
              <AlertTriangle className="w-6 h-6 text-red-600 flex-shrink-0" />
              <h2 className="font-bold text-lg">
                {ERR_HINT[initError.code] || initError.code}
              </h2>
            </div>
            <p className="text-xs text-red-700 leading-relaxed">{initError.message}</p>
            <div className="pt-2 flex space-x-3">
              <button
                onClick={() => loadMetadata()}
                className="bg-red-600 text-white text-xs px-4 py-2 rounded-lg font-semibold hover:bg-red-700 transition"
              >
                Thử lại
              </button>
              {!useMock && (
                <button
                  onClick={handleToggleMock}
                  className="bg-amber-600 text-white text-xs px-4 py-2 rounded-lg font-semibold hover:bg-amber-700 transition"
                >
                  Bật Mock Data để tiếp tục
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {!initError && (
        <div className="flex-1 flex flex-col lg:flex-row max-w-7xl mx-auto w-full">
          {/* Sidebar */}
          <Sidebar
            cities={cities}
            health={health}
            filters={filters}
            onChangeFilters={setFilters}
            onResetFilters={handleResetFilters}
            onRefreshData={handleHardRefresh}
            isLoading={isLoadingMeta || isLoadingData}
          />

          {/* Main Dashboard Content */}
          <main className="flex-1 p-4 lg:p-6 overflow-x-hidden space-y-6">
            {/* Điều hướng: màn hình nền tảng + nhóm màn hình quy hoạch (giai đoạn 3) */}
            <div className="border-b border-slate-200 bg-white px-2 rounded-xl shadow-xs">
              <nav className="flex flex-wrap items-stretch" aria-label="Màn hình dashboard">
                {baseRoutes.map((def) => (
                  <NavButton
                    key={def.id}
                    def={def}
                    active={route === def.id}
                    onSelect={navigate}
                  />
                ))}

                <span className="mx-1 my-auto h-8 w-px flex-shrink-0 bg-slate-200" aria-hidden />

                <span className="flex flex-shrink-0 items-center px-1 text-[10px] font-bold uppercase tracking-[0.08em] text-slate-400">
                  Quy hoạch
                </span>

                {planningRoutes.map((def) => (
                  <NavButton
                    key={def.id}
                    def={def}
                    active={route === def.id}
                    onSelect={navigate}
                  />
                ))}
              </nav>
            </div>

            {/* TAB: Tình trạng pipeline */}
            {route === 'pipeline' && <PipelineStatus health={health} />}

            {/* TAB: Form dự báo */}
            {route === 'prediction' && <PredictionForm cities={cities} health={health} />}

            {/* Màn hình F5: dùng khung chung ScreenFrame + nội dung sẵn có */}
            {route === 'quality' && currentCityMeta && (
              <QualityScreen
                health={health}
                cityMeta={currentCityMeta}
                filters={filters}
                refreshKey={refreshKey}
              />
            )}

            {/* Màn hình F8 (LA-3.3) */}
            {route === 'bottleneck' && currentCityMeta && (
              <BottleneckScreen
                health={health}
                cityMeta={currentCityMeta}
                filters={filters}
                refreshKey={refreshKey}
              />
            )}

            {/* Màn hình "Bối cảnh thành phố" (7.6): khung + vị trí các khối */}
            {route === 'context' && (
              <PlannedScreen
                title="Bối cảnh thành phố"
                description="Chỉ số lưu lượng theo năm của một thành phố, đặt cạnh giá nhiên liệu, số xe trên 1000 dân, dân số, GDP và NO2 trung bình năm."
                health={health}
                capability={{ name: 'context', label: 'Dữ liệu bối cảnh' }}
                blocks={[
                  { title: 'Chỉ số lưu lượng theo năm', body: 'Chuỗi năm của thành phố trong release hiện tại.' },
                  { title: 'Giá nhiên liệu', body: 'Xăng/diesel, giá danh nghĩa và giá thực theo HICP.' },
                  { title: 'Số xe trên 1000 dân', body: 'Kèm vehicles_scope để biết cấp hành chính của số liệu.' },
                  { title: 'Dân số', body: 'Số dân theo năm, kèm pop_scope.' },
                  { title: 'GDP', body: 'GDP theo năm, triệu EUR và GDP/người theo giá thực.' },
                  { title: 'NO2 trung bình năm', body: 'Trung bình năm của các trạm đo khí trong thành phố.' }
                ]}
              />
            )}

            {/* Màn hình F2: khung; phần bản đồ làm ở bước sau (7.2, 7.9) */}
            {route === 'placement' && (
              <PlannedScreen
                code="F2"
                title="Gợi ý đặt máy đếm"
                description="Năm tới nên đặt thêm hoặc dời máy đếm ở đâu? Danh sách điểm đề xuất theo mức bất định của F1 và chi phí di chuyển."
                health={health}
                capability={{ name: 'placement', label: 'Dữ liệu F2' }}
                blocks={[
                  { title: 'Bản đồ điểm đặt máy đề xuất', body: 'Lớp bản đồ dùng lại MapView; tô điểm ưu tiên theo lợi ích kỳ vọng.' },
                  { title: 'Bảng phân bổ theo thành phố/năm', body: 'Bảng phân bổ và danh sách điểm đề xuất trong release.' },
                  { title: 'So sánh với mạng máy hiện có', body: 'Điểm đề xuất đặt cạnh trạm đang đếm và vùng trống của lớp AADT toàn mạng.' },
                  { title: 'Bất định của dự báo', body: 'Khoảng dự báo của lớp AADT toàn mạng là đầu vào, không chỉ điểm trung tâm.' }
                ]}
              />
            )}

            {/* Data Error Banner */}
            {dataError && isTrafficScreen && (
              <div className="bg-red-50 border border-red-200 text-red-900 p-4 rounded-xl text-xs space-y-2">
                <div className="font-bold flex items-center space-x-2">
                  <AlertTriangle className="w-4 h-4 text-red-600" />
                  <span>{ERR_HINT[dataError.code] || dataError.code}</span>
                </div>
                <p>{dataError.message}</p>
              </div>
            )}

            {/* No Data for this filter banner */}
            {!isLoadingData && trafficRows.length === 0 && !dataError && isTrafficScreen && (
              <div className="bg-white p-8 rounded-xl border border-slate-200 text-center space-y-3">
                <p className="text-sm text-slate-600 font-medium">
                  Không có dữ liệu với bộ lọc này ({filters.city} | {filters.year} | {filters.metric}).
                </p>
                <button
                  onClick={(e) => handleResetFilters(null)}
                  className="inline-flex items-center space-x-1.5 bg-blue-600 text-white text-xs px-4 py-2 rounded-lg font-semibold hover:bg-blue-700 transition"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Reset bộ lọc</span>
                </button>
              </div>
            )}

            {/* Inconsistent filter / response validation check */}
            {trafficRows.length > 0 &&
              isTrafficScreen &&
              trafficRows.some(
                (r) =>
                  r.city !== filters.city ||
                  r.year !== filters.year ||
                  r.metric_type !== filters.metric ||
                  (filters.flow && r.flow_scope !== filters.flow)
              ) && (
                <div className="bg-red-100 border border-red-300 text-red-950 p-4 rounded-xl text-xs">
                  <strong>Lỗi nghiêm trọng:</strong> Response không khớp filter (city/năm/metric/flow). Dừng render để tránh trộn dữ liệu.
                </div>
              )}

            {/* Unit mismatch warning */}
            {isTrafficScreen && trafficUnit !== EXPECTED_UNIT && (
              <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs">
                Đơn vị response là '{trafficUnit}', khác {EXPECTED_UNIT}.
              </div>
            )}

            {/* TAB 1: Tổng quan & EDA */}
            {route === 'overview' && trafficRows.length > 0 && currentCityMeta && (
              <div className="space-y-6">
                {/* Warnings List */}
                {warningsList.map((w, idx) => (
                  <div
                    key={idx}
                    className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-xl text-xs flex items-center space-x-2"
                  >
                    <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
                    <span>{w}</span>
                  </div>
                ))}

                {/* KPI Cards */}
                <KpiCards rows={trafficRows} cityMeta={currentCityMeta} filters={filters} />

                {/* Charts Section */}
                <ChartsSection rows={trafficRows} filters={filters} />

                {/* Team 2 EDA Table */}
                <EdaStatsTable eda={edaData} note={notes.eda} />

                {/* Team 3 Temporal Trends */}
                <TemporalTrends temporal={temporalData} note={notes.temporal} filters={filters} />

                {/* Raw Data Table */}
                <RawDataTable rows={trafficRows} />

                {/* Data Diagnostics */}
                <DataDiagnostics rows={trafficRows} filters={filters} useMock={useMock} />
              </div>
            )}

            {/* TAB 2: Bản đồ Web GIS (+ lớp F1 LA-3.2) */}
            {route === 'map' && trafficRows.length > 0 && currentCityMeta && (
              <div>
                <MapView
                  rows={trafficRows}
                  filters={filters}
                  cityMeta={currentCityMeta}
                  onSelectPoint={setSelectedPoint}
                  selectedPoint={selectedPoint}
                />
                <PointDetailModal
                  point={selectedPoint}
                  onClose={() => setSelectedPoint(null)}
                />
              </div>
            )}
          </main>
        </div>
      )}
    </div>
  );
};
export default App;
