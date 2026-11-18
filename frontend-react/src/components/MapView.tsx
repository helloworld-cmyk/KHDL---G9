import { useEffect, useMemo, useState } from 'react'
import L from 'leaflet'
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import { RotateCcw } from 'lucide-react'
import clsx from 'clsx'
import type { City, LayerPoint, TrafficRow } from '../lib/types'
import { getLayer } from '../lib/api'
import { dataKindLabel, flagLabel, osmTypeLabel } from '../lib/labels'
import { clamp, fmtInt } from '../lib/format'
import { EmptyState, Notice, Section, Spinner } from './ui'

interface MapViewProps {
  rows: TrafficRow[]
  cityMeta: City
  city: string
  year: number
  limit: number
  caps: Record<string, boolean>
}

type Mode = 'aadt' | 'cluster' | 'lisa' | 'graph'
type LayerName = 'clusters' | 'lisa' | 'graph'
type Layers = Record<LayerName, LayerPoint[]>

const EMPTY_LAYERS: Layers = { clusters: [], lisa: [], graph: [] }
const CLUSTER_PALETTE = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']
const LISA_COLORS: Record<string, string> = {
  HH: '#d7191c',
  LL: '#2c7bb6',
  HL: '#fdae61',
  LH: '#abd9e9',
  'Not Significant': '#b4b4b4',
}
const GRAPH_COLS = ['betweenness', 'degree', 'closeness', 'density'] as const
type GraphCol = (typeof GRAPH_COLS)[number]
const GRAPH_LABELS: Record<GraphCol, string> = {
  betweenness: 'Betweenness',
  degree: 'Bậc',
  closeness: 'Closeness',
  density: 'Mật độ',
}

function FitBounds({
  rows,
  center,
  nonce,
}: {
  rows: TrafficRow[]
  center: [number, number] | null
  nonce: number
}) {
  const map = useMap()
  useEffect(() => {
    if (rows.length > 0) {
      const bounds = L.latLngBounds(rows.map((row) => [row.lat, row.lon] as [number, number]))
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 13 })
    } else if (center) {
      map.setView([center[1], center[0]], 11)
    }
  }, [rows, center, nonce, map])
  return null
}

export default function MapView({ rows, cityMeta, city, year, limit, caps }: MapViewProps) {
  const [showPoints, setShowPoints] = useState(true)
  const [showClusters, setShowClusters] = useState(false)
  const [showLisa, setShowLisa] = useState(false)
  const [showGraph, setShowGraph] = useState(false)
  const [mode, setMode] = useState<Mode>('aadt')
  const [graphCol, setGraphCol] = useState<GraphCol>('betweenness')
  const [layers, setLayers] = useState<Layers>(EMPTY_LAYERS)
  const [layerLoading, setLayerLoading] = useState(false)
  const [layerNote, setLayerNote] = useState<string | null>(null)
  const [nonce, setNonce] = useState(0)

  const spatialOk = Boolean(caps.spatial)
  const graphOk = Boolean(caps.graph)

  useEffect(() => {
    const controller = new AbortController()
    const load = async () => {
      const next: Layers = { clusters: [], lisa: [], graph: [] }
      const notes: string[] = []
      const jobs: Array<Promise<void>> = []
      const fetchLayer = async (name: LayerName) => {
        try {
          const data = await getLayer(name, city, year, limit, controller.signal)
          next[name] = data
          if (data.length === 0) notes.push(name)
        } catch (error) {
          if (controller.signal.aborted) return
          notes.push(name)
        }
      }
      if (showClusters && spatialOk) jobs.push(fetchLayer('clusters'))
      if (showLisa && spatialOk) jobs.push(fetchLayer('lisa'))
      if (showGraph && graphOk) jobs.push(fetchLayer('graph'))
      if (!jobs.length) {
        setLayers(EMPTY_LAYERS)
        setLayerNote(null)
        setLayerLoading(false)
        return
      }
      setLayerLoading(true)
      setLayerNote(null)
      setLayers(EMPTY_LAYERS)
      await Promise.all(jobs)
      if (controller.signal.aborted) return
      setLayers(next)
      setLayerNote(
        notes.length
          ? `Lớp ${notes.map((name) => (name === 'clusters' ? 'phân cụm' : name === 'lisa' ? 'LISA' : 'trung tâm mạng lưới')).join(', ')} chưa có dữ liệu cho bộ lọc này.`
          : null,
      )
      setLayerLoading(false)
    }
    void load()
    return () => controller.abort()
  }, [showClusters, showLisa, showGraph, spatialOk, graphOk, city, year, limit])

  const clusterById = useMemo(
    () => new Map(layers.clusters.map((point) => [point.location_id, point])),
    [layers.clusters],
  )
  const lisaById = useMemo(
    () => new Map(layers.lisa.map((point) => [point.location_id, point])),
    [layers.lisa],
  )
  const graphById = useMemo(
    () => new Map(layers.graph.map((point) => [point.location_id, point])),
    [layers.graph],
  )

  const modes = useMemo(() => {
    const list: Mode[] = ['aadt']
    if (showClusters) list.push('cluster')
    if (showLisa) list.push('lisa')
    if (showGraph) list.push('graph')
    return list
  }, [showClusters, showLisa, showGraph])

  useEffect(() => {
    if (!modes.includes(mode)) setMode('aadt')
  }, [mode, modes])

  const logBounds = useMemo(() => {
    const values = rows.map((row) => Math.log10(row.value))
    return {
      min: values.length ? Math.min(...values) : 0,
      max: values.length ? Math.max(...values) : 1,
    }
  }, [rows])

  const graphBounds = useMemo(() => {
    const values = layers.graph
      .map((point) => Number(point[graphCol]))
      .filter((value) => Number.isFinite(value))
    return {
      min: values.length ? Math.min(...values) : 0,
      max: values.length ? Math.max(...values) : 1,
    }
  }, [layers.graph, graphCol])

  const colorOf = (row: TrafficRow): string => {
    if (mode === 'cluster') {
      const extra = clusterById.get(row.location_id)
      const id = Number(extra?.cluster_id)
      return Number.isFinite(id) ? CLUSTER_PALETTE[id % CLUSTER_PALETTE.length] : '#cbd5e1'
    }
    if (mode === 'lisa') {
      const extra = lisaById.get(row.location_id)
      const quadrant = String(extra?.lisa_quadrant ?? '')
      if (quadrant && quadrant !== 'Not Significant' && LISA_COLORS[quadrant]) {
        return LISA_COLORS[quadrant]
      }
      return '#b4b4b4'
    }
    if (mode === 'graph') {
      const extra = graphById.get(row.location_id)
      const value = Number(extra?.[graphCol])
      if (!Number.isFinite(value)) return '#cbd5e1'
      const norm = clamp((value - graphBounds.min) / Math.max(graphBounds.max - graphBounds.min, 1e-9), 0, 1)
      return `rgb(${Math.round(255 * norm)}, ${Math.round(180 * (1 - norm))}, 120)`
    }
    const norm = clamp(
      (Math.log10(row.value) - logBounds.min) / Math.max(logBounds.max - logBounds.min, 1e-9),
      0,
      1,
    )
    return `rgb(${Math.round(255 * norm)}, ${Math.round(80 * (1 - norm))}, ${Math.round(255 * (1 - norm))})`
  }

  const radiusOf = (row: TrafficRow) => clamp(Math.log10(row.value + 1) * 1.4, 2.5, 8)
  const visible = showPoints || mode !== 'aadt'
  const center: [number, number] = cityMeta.center
    ? [cityMeta.center[1], cityMeta.center[0]]
    : rows.length
      ? [rows[0].lat, rows[0].lon]
      : [48.85, 2.35]

  const modeOptions: Array<{ value: Mode; label: string }> = [
    { value: 'aadt', label: 'Lưu lượng' },
    { value: 'cluster', label: 'Phân cụm' },
    { value: 'lisa', label: 'Điểm nóng LISA' },
    { value: 'graph', label: 'Trung tâm mạng lưới' },
  ]

  return (
    <div>
      <Section
        title="Bản đồ"
        sub="Bật lớp phân tích để đổi cách tô màu; lớp chưa có dữ liệu sẽ được ẩn."
      />

      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        <label className="flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink-2">
          <input
            type="checkbox"
            checked={showPoints}
            onChange={(event) => setShowPoints(event.target.checked)}
            className="h-4 w-4 accent-blue-700"
          />
          Điểm đo
        </label>
        <label
          className={clsx(
            'flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink-2',
            !spatialOk && 'cursor-not-allowed opacity-50',
          )}
          title={spatialOk ? 'Nhóm các trạm có đặc điểm lưu lượng tương tự.' : 'Lớp này chưa sẵn sàng cho dữ liệu hiện tại.'}
        >
          <input
            type="checkbox"
            checked={showClusters}
            disabled={!spatialOk}
            onChange={(event) => {
              setShowClusters(event.target.checked)
              if (event.target.checked) setMode('cluster')
            }}
            className="h-4 w-4 accent-blue-700"
          />
          Phân cụm không gian
        </label>
        <label
          className={clsx(
            'flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink-2',
            !spatialOk && 'cursor-not-allowed opacity-50',
          )}
          title={spatialOk ? 'Cụm không gian có ý nghĩa thống kê (cao/cao, thấp/thấp…).' : 'Lớp này chưa sẵn sàng cho dữ liệu hiện tại.'}
        >
          <input
            type="checkbox"
            checked={showLisa}
            disabled={!spatialOk}
            onChange={(event) => {
              setShowLisa(event.target.checked)
              if (event.target.checked) setMode('lisa')
            }}
            className="h-4 w-4 accent-blue-700"
          />
          Điểm nóng LISA
        </label>
        <label
          className={clsx(
            'flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink-2',
            !graphOk && 'cursor-not-allowed opacity-50',
          )}
          title={graphOk ? 'Betweenness, degree, closeness trên mạng đường OSM.' : 'Lớp này chưa sẵn sàng cho dữ liệu hiện tại.'}
        >
          <input
            type="checkbox"
            checked={showGraph}
            disabled={!graphOk}
            onChange={(event) => {
              setShowGraph(event.target.checked)
              if (event.target.checked) setMode('graph')
            }}
            className="h-4 w-4 accent-blue-700"
          />
          Trung tâm mạng lưới
        </label>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <div className="flex flex-wrap gap-1 rounded-lg border border-line bg-surface-2 p-1" role="group" aria-label="Tô màu theo">
          {modeOptions
            .filter((option) => modes.includes(option.value))
            .map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={mode === option.value}
                onClick={() => setMode(option.value)}
                className={clsx(
                  'rounded-md px-3 py-1.5 text-xs font-semibold transition',
                  mode === option.value
                    ? 'bg-primary text-white shadow-sm'
                    : 'text-muted hover:bg-surface hover:text-ink',
                )}
              >
                {option.label}
              </button>
            ))}
        </div>
        {mode === 'graph' && layers.graph.length > 0 && (
          <select
            value={graphCol}
            onChange={(event) => setGraphCol(event.target.value as GraphCol)}
            className="rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink-2"
            aria-label="Chỉ số mạng lưới"
          >
            {GRAPH_COLS.map((column) => (
              <option key={column} value={column}>
                {GRAPH_LABELS[column]}
              </option>
            ))}
          </select>
        )}
        <button
          type="button"
          onClick={() => setNonce((value) => value + 1)}
          className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-semibold text-ink-2 transition hover:border-primary hover:text-primary"
        >
          <RotateCcw size={13} aria-hidden="true" />
          Đặt lại góc nhìn
        </button>
      </div>

      {layerLoading && <div className="mt-3"><Spinner label="Đang tải lớp bản đồ…" /></div>}
      {!layerLoading && layerNote && (
        <div className="mt-3">
          <Notice tone="info">{layerNote}</Notice>
        </div>
      )}
      {!showPoints && mode === 'aadt' && (
        <div className="mt-3">
          <Notice tone="info">Điểm đo đang tắt. Bật Điểm đo hoặc một lớp phân tích để xem dữ liệu.</Notice>
        </div>
      )}
      {!showPoints && mode !== 'aadt' && (
        <p className="mt-3 text-xs text-muted">
          Điểm đo đang tắt – các điểm hiển thị được tô màu theo lớp phân tích đã bật.
        </p>
      )}

      <div className="mt-3 overflow-hidden rounded-xl border border-line bg-surface">
        {rows.length === 0 ? (
          <div className="p-4">
            <EmptyState title="Không có điểm đo" body="Thử đổi thành phố, năm hoặc bỏ lọc nhãn sạch." />
          </div>
        ) : (
          <div className="h-[540px] w-full">
            <MapContainer center={center} zoom={11} scrollWheelZoom preferCanvas className="h-full w-full">
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://tile.openstreetmap.de/{z}/{x}/{y}.png"
                maxZoom={19}
              />
              <FitBounds rows={rows} center={cityMeta.center} nonce={nonce} />
              {rows.map((row, index) => (
                <CircleMarker
                  key={`${row.location_id}-${row.direction}-${index}`}
                  center={[row.lat, row.lon]}
                  radius={visible ? radiusOf(row) : 0}
                  pathOptions={{
                    color: colorOf(row),
                    fillColor: colorOf(row),
                    fillOpacity: visible ? 0.78 : 0,
                    weight: 0.6,
                    opacity: visible ? 0.9 : 0,
                  }}
                >
                  <Popup>
                    <div className="space-y-1">
                      <div className="font-mono text-[10px] text-slate-500">{row.location_id}</div>
                      <div className="text-base font-semibold text-ink">{fmtInt(row.value)} xe/ngày</div>
                      <div className="text-xs text-slate-600">
                        {osmTypeLabel(row.osm_type)} · {dataKindLabel(row.data_kind)}
                      </div>
                      {row.quality_flags.length > 0 && (
                        <div className="text-[11px] text-slate-500">
                          Cờ: {row.quality_flags.map(flagLabel).join(', ')}
                        </div>
                      )}
                    </div>
                  </Popup>
                </CircleMarker>
              ))}
            </MapContainer>
          </div>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted">
        {mode === 'aadt' && (
          <span className="inline-flex items-center gap-2">
            Lưu lượng thấp
            <span className="h-2 w-24 rounded-full bg-gradient-to-r from-blue-600 via-purple-500 to-red-600" />
            cao
          </span>
        )}
        {mode === 'cluster' &&
          CLUSTER_PALETTE.slice(0, 5).map((color, index) => (
            <span key={color} className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} />
              Nhóm {index}
            </span>
          ))}
        {mode === 'lisa' &&
          Object.entries(LISA_COLORS).map(([key, color]) => (
            <span key={key} className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} />
              {key === 'Not Significant' ? 'Không có ý nghĩa' : `${key} – ${key === 'HH' ? 'cao/cao' : key === 'LL' ? 'thấp/thấp' : key === 'HL' ? 'cao/thấp' : 'thấp/cao'}`}
            </span>
          ))}
        {mode === 'graph' && <span>Xanh lục = chỉ số thấp → đỏ = cao. Xám = thiếu giá trị.</span>}
      </div>
      <p className="mt-2 text-xs text-muted">
        Nền: © OpenStreetMap contributors · nền được làm nhạt để điểm đo dễ đọc. Nhấn vào một điểm để xem chi tiết.
      </p>
    </div>
  )
}
