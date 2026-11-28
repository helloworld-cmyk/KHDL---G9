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
import { HealthTab } from './components/HealthTab/HealthTab';
import { Activity, BarChart3, Map, Sparkles, Workflow, AlertTriangle, RotateCcw } from 'lucide-react';

// Hàm thuần: chọn thành phố ưu tiên, nếu không có thì lấy thành phố có nhiều điểm đo nhất
const pickCity = (list: CityMeta[], preferred?: string | null): CityMeta | undefined =>
  list.find((c) => c.city === preferred && (c.n_locations ?? 0) > 0) ??
  [...list]
    .filter((c) => (c.n_locations ?? 0) > 0)
    .sort((a, b) => (b.n_locations ?? 0) - (a.n_locations ?? 0))[0] ??
  list[0];

const cityToFilters = (c: CityMeta) => ({
  city: c.city,
  year: c.year_max,
  metric: c.metric_types[0] || 'AADT',
});

export const App: React.FC = () => {
  const [useMock, setUseMockState] = useState<boolean>(getUseMock());
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [cities, setCities] = useState<CityMeta[]>([]);
  const [activeTab, setActiveTab] = useState<'overview' | 'map' | 'health' | 'prediction' | 'pipeline'>('overview');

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
  // Tăng mỗi lần đổi Mock / Làm mới để tab Sức khỏe trạm tự tải lại hai năm.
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
    setRefreshKey((key) => key + 1);           // tab Sức khỏe trạm tải lại hai năm
  }, [loadMetadata, filters.city]);

  const currentCityMeta = cities.find((c) => c.city === filters.city) || cities[0];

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
            {/* Tab Navigation Navigation */}
            <div className="border-b border-slate-200 bg-white px-2 rounded-xl shadow-xs">
              <nav className="flex space-x-2 overflow-x-auto sm:space-x-4">
                <button
                  onClick={() => setActiveTab('overview')}
                  className={`flex items-center space-x-2 py-3 px-3 sm:px-4 text-xs sm:text-sm font-semibold border-b-2 transition ${activeTab === 'overview'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                    }`}
                >
                  <BarChart3 className="w-4 h-4" />
                  <span>Tổng quan & EDA</span>
                </button>

                <button
                  onClick={() => setActiveTab('map')}
                  className={`flex items-center space-x-2 py-3 px-3 sm:px-4 text-xs sm:text-sm font-semibold border-b-2 transition ${activeTab === 'map'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                    }`}
                >
                  <Map className="w-4 h-4" />
                  <span>Bản đồ (Web GIS)</span>
                </button>

                <button
                  onClick={() => setActiveTab('health')}
                  className={`flex items-center space-x-2 py-3 px-3 sm:px-4 text-xs sm:text-sm font-semibold border-b-2 transition ${activeTab === 'health'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                    }`}
                >
                  <Activity className="w-4 h-4" />
                  <span>Sức khỏe trạm</span>
                </button>

                <button
                  onClick={() => setActiveTab('prediction')}
                  className={`flex items-center space-x-2 py-3 px-3 sm:px-4 text-xs sm:text-sm font-semibold border-b-2 transition ${activeTab === 'prediction'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                    }`}
                >
                  <Sparkles className="w-4 h-4" />
                  <span>Dự báo AADT</span>
                </button>

                <button
                  onClick={() => setActiveTab('pipeline')}
                  className={`flex items-center space-x-2 py-3 px-3 sm:px-4 text-xs sm:text-sm font-semibold border-b-2 transition ${activeTab === 'pipeline'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                    }`}
                >
                  <Workflow className="w-4 h-4" />
                  <span>Tình trạng pipeline</span>
                </button>
              </nav>
            </div>

            {/* TAB 4: Pipeline Status */}
            {activeTab === 'pipeline' && <PipelineStatus health={health} />}

            {/* TAB 3: Prediction Form */}
            {activeTab === 'prediction' && (
              <PredictionForm cities={cities} health={health} />
            )}

            {/* TAB: Sức khỏe trạm (tự tải cả năm nay và năm trước) */}
            {activeTab === 'health' && currentCityMeta && (
              <HealthTab cityMeta={currentCityMeta} filters={filters} refreshKey={refreshKey} />
            )}

            {/* Data Error Banner */}
            {dataError && activeTab !== 'pipeline' && activeTab !== 'prediction' && activeTab !== 'health' && (
              <div className="bg-red-50 border border-red-200 text-red-900 p-4 rounded-xl text-xs space-y-2">
                <div className="font-bold flex items-center space-x-2">
                  <AlertTriangle className="w-4 h-4 text-red-600" />
                  <span>{ERR_HINT[dataError.code] || dataError.code}</span>
                </div>
                <p>{dataError.message}</p>
              </div>
            )}

            {/* No Data for this filter banner */}
            {!isLoadingData && trafficRows.length === 0 && !dataError && activeTab !== 'pipeline' && activeTab !== 'prediction' && activeTab !== 'health' && (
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
              (activeTab === 'overview' || activeTab === 'map') &&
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
            {trafficUnit !== EXPECTED_UNIT && (
              <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs">
                Đơn vị response là '{trafficUnit}', khác {EXPECTED_UNIT}.
              </div>
            )}

            {/* TAB 1: Tổng quan & EDA */}
            {activeTab === 'overview' && trafficRows.length > 0 && currentCityMeta && (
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

            {/* TAB 2: Bản đồ Web GIS */}
            {activeTab === 'map' && trafficRows.length > 0 && currentCityMeta && (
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