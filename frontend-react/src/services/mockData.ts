import {
  HealthResponse,
  CityMeta,
  TrafficRow,
  EdaItem,
  TemporalItem,
  ModelSchema,
  PredictionRequest,
  PredictionResponse,
  PipelineRun,
  PipelineStep,
  NetworkAadtFeature,
  BottleneckStationFeature,
  BottleneckCutFeature,
  BottleneckNodeFeature,
  CityContext,
  ContextYear,
  TrafficIndexSeries
} from '../types';
import { FLOW_SCOPES } from '../config';

// Deterministic Pseudo-Random Generator (Murmur3 / mulberry32 style)
function createRng(seedStr: string) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < seedStr.length; i++) {
    h = Math.imul(h ^ seedStr.charCodeAt(i), 16777619);
  }
  let state = h >>> 0;
  return {
    next: () => {
      state |= 0;
      state = (state + 0x6d2b79f5) | 0;
      let t = Math.imul(state ^ (state >>> 15), 1 | state);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    },
    normal: (mean = 0, std = 1) => {
      // Box-Muller transform
      let u1 = 0, u2 = 0;
      while (u1 === 0) u1 = ((state = (state + 0x6d2b79f5) | 0) >>> 0) / 4294967296;
      while (u2 === 0) u2 = ((state = (state + 0x6d2b79f5) | 0) >>> 0) / 4294967296;
      const z0 = Math.sqrt(-2.0 * Math.log(u1)) * Math.cos(2.0 * Math.PI * u2);
      return z0 * std + mean;
    },
    choice: <T>(arr: T[]): T => {
      const idx = Math.floor((((state = (state + 0x6d2b79f5) | 0) >>> 0) / 4294967296) * arr.length);
      return arr[idx];
    },
    choiceWeighted: <T>(arr: T[], weights: number[]): T => {
      const sum = weights.reduce((a, b) => a + b, 0);
      let r = (((state = (state + 0x6d2b79f5) | 0) >>> 0) / 4294967296) * sum;
      for (let i = 0; i < arr.length; i++) {
        if (r < weights[i]) return arr[i];
        r -= weights[i];
      }
      return arr[arr.length - 1];
    },
    integers: (min: number, max: number) => {
      return Math.floor((((state = (state + 0x6d2b79f5) | 0) >>> 0) / 4294967296) * (max - min)) + min;
    }
  };
}

export class MockHttpError extends Error {
  status: number;
  code: string;
  details: Record<string, any>;
  constructor(status: number, code: string, message: string, details = {}) {
    super(message);
    this.name = 'MockHttpError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface CityDef {
  country: string;
  y: [number, number];
  center: [number, number] | null;
  metrics: string[];
  kinds: string[];
  warn: string | null;
}

const CITIES: Record<string, CityDef> = {
  London: {
    country: 'United Kingdom',
    y: [2015, 2024],
    center: [-0.1276, 51.5072],
    metrics: ['AADT', 'TR_AADT', '2W_AADT'],
    kinds: ['observed', 'provider_estimated'],
    warn: 'Một phần dữ liệu là provider_estimated'
  },
  Madrid: {
    country: 'Spain',
    y: [2018, 2024],
    center: [-3.7038, 40.4168],
    metrics: ['AADT'],
    kinds: ['observed'],
    warn: null
  },
  Amsterdam: {
    country: 'Netherlands',
    y: [2020, 2024],
    center: [4.9041, 52.3676],
    metrics: ['AADT'],
    kinds: ['modelled'],
    warn: 'Modelled Traffic'
  },
  Helsinki: {
    country: 'Finland',
    y: [2019, 2024],
    center: null,
    metrics: ['AADT'],
    kinds: ['proxy'],
    warn: 'Weekday Proxy'
  },
  Vienna: {
    country: 'Austria',
    y: [2015, 2024],
    center: [16.3738, 48.2082],
    metrics: ['AADT'],
    kinds: ['observed'],
    warn: null
  }
};

const OSM_TYPES = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'residential'];
const BASE_AADT: Record<string, number> = {
  motorway: 60000,
  trunk: 30000,
  trunk_link: 14000,
  primary: 22000,
  primary_link: 9000,
  secondary: 11000,
  tertiary: 6000,
  residential: 1500,
  service: 3000
};
const POINT_COUNT = 400;
const STEPS = ['fetch', 'lake_push', 'parse', 'quality_gate', 'build', 'eda', 'temporal', 'graph', 'spatial', 'train', 'reload'];

let currentScenario: 'history' | 'acceptance' | 'no_new_data' | 'none' = 'history';

export function setMockScenario(scenario: 'history' | 'acceptance' | 'no_new_data' | 'none') {
  currentScenario = scenario;
}

export function getMockScenario() {
  return currentScenario;
}

function getYearMax(city: string): number {
  if (currentScenario !== 'none') {
    const history = getPipelineHistory();
    for (const run of history) {
      if (run.status === 'success' && run.new_data?.some((x) => x.city === city && x.year === 2025)) {
        return 2025;
      }
    }
  }
  return CITIES[city]?.y[1] || 2024;
}

function getGeo(city: string, m: CityDef) {
  const rng = createRng(`geo_${city}`);
  const cx = m.center ? m.center[0] : 24.94;
  const cy = m.center ? m.center[1] : 60.17;
  const speeds = [32.1868, 48.2802, 64.3737, 80.4672];
  const list = [];
  for (let i = 0; i < POINT_COUNT; i++) {
    const lon = cx + rng.normal(0, 0.06);
    const lat = cy + rng.normal(0, 0.04);
    const osm = rng.choiceWeighted(OSM_TYPES, [0.04, 0.06, 0.15, 0.2, 0.2, 0.35]);
    const lanes = rng.next() < 0.15 ? null : rng.integers(1, 5);
    const speed = rng.next() < 0.2 ? null : rng.choice(speeds);
    const oneway = rng.next() < 0.3;
    list.push({ i, lon, lat, osm, lanes, speed, oneway });
  }
  return list;
}

function getCentreFactor(g: { lon: number; lat: number }, m: CityDef): number {
  const cx = m.center ? m.center[0] : 24.94;
  const cy = m.center ? m.center[1] : 60.17;
  const dist = Math.hypot(g.lon - cx, g.lat - cy);
  return 0.25 + 3.0 * Math.exp(-Math.pow(dist / 0.045, 2));
}

// Generate Layers (clusters, LISA, graph)
const layerCache = new Map<string, any>();

function getLayerTables(city: string, year: number) {
  const cacheKey = `${city}_${year}`;
  if (layerCache.has(cacheKey)) return layerCache.get(cacheKey);

  const m = CITIES[city];
  const geo = getGeo(city, m);
  const rng = createRng(`layers_${city}_${year}`);
  const n = geo.length;

  // Simulate clustering (5 clusters)
  const lab = new Int32Array(n);
  for (let i = 0; i < n; i++) {
    lab[i] = Math.floor(rng.next() * 5);
  }

  // Simulate LISA quadrants (HH, LL, HL, LH, Not Significant)
  const quads = ['HH', 'LL', 'HL', 'LH', 'Not Significant'] as const;
  const quad = new Array<string>(n);
  const p = new Float32Array(n);
  const q = new Float32Array(n);

  for (let i = 0; i < n; i++) {
    const pVal = rng.next();
    p[i] = pVal;
    q[i] = Math.min(1.0, pVal * 1.2);
    if (pVal < 0.05) {
      quad[i] = quads[Math.floor(rng.next() * 4)];
    } else {
      quad[i] = 'Not Significant';
    }
  }

  // Simulate Graph centrality
  const deg = new Int32Array(n);
  const close = new Float32Array(n);
  const btw = new Float32Array(n);
  const dens = new Float32Array(n);

  for (let i = 0; i < n; i++) {
    deg[i] = rng.integers(2, 14);
    close[i] = Number((0.2 + 0.8 * rng.next()).toFixed(4));
    btw[i] = Number((rng.next() * 0.9).toFixed(4));
    dens[i] = Number((0.1 + 0.8 * rng.next()).toFixed(4));
  }

  const res = { lab, quad, p, q, deg, close, btw, dens };
  layerCache.set(cacheKey, res);
  return res;
}

// Pipeline history
function getPipelineHistory(): PipelineRun[] {
  const specs = [
    { status: 'success', release: 1, release_id: '20261116T031500Z', startText: '2026-11-16T03:15:00Z' },
    { status: 'no_new_data', release: 1, release_id: null, startText: '2026-11-16T03:40:00Z' },
    { status: 'success', release: 2, release_id: '20261117T031500Z', startText: '2026-11-17T03:15:00Z' }
  ];

  if (currentScenario === 'acceptance') {
    specs.push({ status: 'failed', release: 2, release_id: null, startText: '2026-11-17T03:50:00Z' });
  } else if (currentScenario === 'no_new_data') {
    specs.push({ status: 'no_new_data', release: 2, release_id: null, startText: '2026-11-17T03:50:00Z' });
  }

  let rowsClean = 330000;
  let maeCur: number | null = null;
  let verCur: string | null = null;
  const runs: PipelineRun[] = [];

  const releases: Record<number, [string, number][]> = {
    1: [['Vienna', 70], ['Zurich', 212], ['Hamburg', 290], ['Oslo', 509]],
    2: [['London', 2045], ['Madrid', 5055]]
  };

  for (const { status, release, release_id, startText } of specs) {
    const start = new Date(startText);
    const runId = startText.replace(/[-:]/g, '').replace('Z', 'Z');
    const rng = createRng(`pipeline_${runId}`);
    const failAt = STEPS.indexOf('quality_gate');

    const steps: PipelineStep[] = [];
    for (let k = 0; k < STEPS.length; k++) {
      const name = STEPS[k];
      let st = 'success';
      let sec = 0;
      let msg: string | null = null;

      if (status === 'success') {
        if (name === 'spatial' && release === 1) {
          st = 'skipped';
          msg = 'no 2025 data for London, Madrid';
          sec = 0.8;
        } else {
          st = 'success';
          sec = Number((2 + rng.next() * 118).toFixed(1));
        }
      } else if (status === 'no_new_data') {
        st = k === 0 ? 'success' : 'not_run';
        sec = k === 0 ? Number((8 + rng.next() * 12).toFixed(1)) : 0.0;
      } else {
        // failed
        if (k < failAt) {
          st = 'success';
          sec = Number((2 + rng.next() * 88).toFixed(1));
        } else if (k === failAt) {
          st = 'failed';
          msg = '1 file bị từ chối';
          sec = Number((1 + rng.next() * 4).toFixed(1));
        } else {
          st = 'not_run';
          sec = 0.0;
        }
      }
      steps.push({ name, status: st, seconds: sec, message: msg });
    }

    const totalSec = steps.reduce((sum, s) => sum + s.seconds, 0);
    const finish = new Date(start.getTime() + totalSec * 1000);

    let newData: any[] = [];
    let data: any = null;
    let model: any = null;
    let quality: any = { files_checked: 0, files_rejected: 0, problems: [] };
    let failedStep: string | null = null;
    let error: string | null = null;

    if (status === 'success') {
      const relItems = releases[release] || [];
      newData = relItems.map(([c, n]) => ({ city: c, year: 2025, layer1_rows: n }));
      const addedRows = relItems.reduce((acc, [, n]) => acc + n, 0);
      rowsClean += addedRows;
      quality = { files_checked: newData.length, files_rejected: 0, problems: [] };
      const fp = Math.abs(rowsClean * 31).toString(16).padEnd(12, '0').slice(0, 12);
      data = { fingerprint: fp, rows_clean: rowsClean, cities: 35, year_max: 2025 };

      const maeNew = release === 1 ? 912.4 : 871.9;
      const promoted = maeCur === null || maeNew < maeCur;
      model = {
        trained: true,
        promoted,
        model_version: promoted ? `hgb-${runId}` : verCur,
        mae_new: maeNew,
        mae_current: maeCur,
        reason: maeCur === null ? 'first_model' : promoted ? 'better_mae' : 'not_better'
      };
      if (promoted) {
        maeCur = maeNew;
        verCur = `hgb-${runId}`;
      }
    } else if (status === 'failed') {
      failedStep = 'quality_gate';
      error = 'Vienna_2025.geojson: thiếu cột location_id; AADT âm ở 3 dòng';
      quality = {
        files_checked: 4,
        files_rejected: 1,
        problems: [
          {
            file: 'datasets/Austria/Vienna/treated/Vienna_2025.geojson',
            problems: ['thiếu cột location_id', 'AADT âm ở 3 dòng']
          }
        ]
      };
    }

    runs.push({
      run_id: runId,
      started_at: start.toISOString(),
      finished_at: finish.toISOString(),
      status,
      release,
      release_id,
      failed_step: failedStep,
      error,
      steps,
      new_data: newData,
      quality,
      data,
      model
    });
  }

  const samples: PipelineRun[] = []
  samples.push({ "run_id": "20261116T031500Z", "started_at": "2026-11-16T03:15:00Z", "finished_at": "2026-11-16T03:21:42Z", "status": "success", "release": 1, "release_id": "20261116T031500Z", "failed_step": null, "error": null, "steps": [{ "name": "fetch", "status": "success", "seconds": 41.2, "message": null }, { "name": "lake_push", "status": "skipped", "seconds": 0.0, "message": "S3_BUCKET not set" }, { "name": "parse", "status": "success", "seconds": 6.3, "message": null }, { "name": "quality_gate", "status": "success", "seconds": 3.1, "message": null }, { "name": "build", "status": "success", "seconds": 58.7, "message": null }, { "name": "eda", "status": "success", "seconds": 12.4, "message": null }, { "name": "temporal", "status": "success", "seconds": 9.8, "message": null }, { "name": "graph", "status": "skipped", "seconds": 0.5, "message": "no graph for any city" }, { "name": "spatial", "status": "skipped", "seconds": 0.8, "message": "no 2025 data for London, Madrid" }, { "name": "train", "status": "success", "seconds": 95.0, "message": null }, { "name": "publish", "status": "success", "seconds": 14.6, "message": null }, { "name": "reload", "status": "skipped", "seconds": 0.1, "message": "restart backend: uvicorn backend.app.main:app" }], "new_data": [{ "city": "Vienna", "year": 2025, "layer1_rows": 70 }], "quality": { "files_checked": 4, "files_rejected": 0, "problems": [] }, "data": { "fingerprint": "0123456789ab", "rows_clean": 0, "cities": 35, "year_max": 2025 }, "model": { "trained": true, "promoted": true, "model_version": "hgb-20261116T031500Z", "mae_new": 0.0, "mae_current": null } })
  samples.push({ "run_id": "20261116T050000Z", "started_at": "2026-11-16T05:00:00Z", "finished_at": "2026-11-16T05:00:04Z", "status": "no_new_data", "release": 1, "release_id": null, "failed_step": null, "error": null, "steps": [{ "name": "fetch", "status": "success", "seconds": 3.9, "message": "no_new_data: no new source revisions" }, { "name": "lake_push", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "parse", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "quality_gate", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "build", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "eda", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "temporal", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "graph", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "spatial", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "train", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "publish", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "reload", "status": "not_run", "seconds": 0.0, "message": null }], "new_data": [], "quality": null, "data": null, "model": null })
  samples.push({ "run_id": "20261117T020000Z", "started_at": "2026-11-17T02:00:00Z", "finished_at": "2026-11-17T02:01:15Z", "status": "failed", "release": 2, "release_id": null, "failed_step": "quality_gate", "error": "London_AADT_2025.geojson: negative AADT in 3 rows", "steps": [{ "name": "fetch", "status": "success", "seconds": 52.0, "message": null }, { "name": "lake_push", "status": "skipped", "seconds": 0.0, "message": "S3_BUCKET not set" }, { "name": "parse", "status": "success", "seconds": 7.4, "message": null }, { "name": "quality_gate", "status": "failed", "seconds": 2.2, "message": "London_AADT_2025.geojson: negative AADT in 3 rows" }, { "name": "build", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "eda", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "temporal", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "graph", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "spatial", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "train", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "publish", "status": "not_run", "seconds": 0.0, "message": null }, { "name": "reload", "status": "not_run", "seconds": 0.0, "message": null }], "new_data": [{ "city": "London", "year": 2025, "layer1_rows": 410 }, { "city": "Madrid", "year": 2025, "layer1_rows": 380 }], "quality": { "files_checked": 2, "files_rejected": 1, "problems": [{ "file": "datasets/United Kingdom/London/treated/London_AADT_2025.geojson", "problems": ["negative AADT in 3 rows"] }] }, "data": null, "model": null })

  return samples;
}

// ---- Mock cho các lớp mở rộng: F1 (network AADT) và F8 (V/C, lát cắt) ----

const NETWORK_SAT_VPH: Record<string, number> = {
  motorway: 2100,
  trunk: 1900,
  primary: 1800,
  secondary: 1700,
  tertiary: 1600,
  residential: 1400
};

const networkCache = new Map<string, NetworkAadtFeature[]>();

/** Lưới đường mô phỏng (vành đai + trục hướng tâm + nhánh) quanh tâm thành phố. */
function getNetworkEdges(city: string, m: CityDef): NetworkAadtFeature[] {
  const cached = networkCache.get(city);
  if (cached) return cached;

  const rng = createRng(`network_${city}`);
  const cx = m.center ? m.center[0] : 24.94;
  const cy = m.center ? m.center[1] : 60.17;
  const features: NetworkAadtFeature[] = [];

  const at = (r: number, angle: number): [number, number] => [
    cx + r * Math.cos(angle),
    cy + r * 0.72 * Math.sin(angle)
  ];

  const pushEdge = (coords: [number, number][], roadClass: 'ring' | 'spoke' | 'local') => {
    const osm =
      roadClass === 'ring'
        ? rng.choiceWeighted(['trunk', 'primary', 'secondary', 'trunk_link'], [0.25, 0.4, 0.25, 0.1])
        : roadClass === 'spoke'
          ? rng.choiceWeighted(['primary', 'secondary', 'tertiary', 'primary_link'], [0.35, 0.35, 0.2, 0.1])
          : rng.choiceWeighted(['tertiary', 'secondary', 'residential', 'service'], [0.35, 0.15, 0.35, 0.15]);

    // Loại đường nhỏ thường dưới ngưỡng số máy đếm → ngoài phạm vi model.
    const major = osm !== 'residential';
    const trongPhamVi = major ? rng.next() > 0.08 : rng.next() < 0.1;
    const mid = coords[Math.floor(coords.length / 2)];
    const aadt = Math.round(
      (BASE_AADT[osm] || 5000) * getCentreFactor({ lon: mid[0], lat: mid[1] }, m) * Math.exp(rng.normal(0, 0.22))
    );
    const pred = trongPhamVi ? Math.max(50, aadt) : null;

    features.push({
      type: 'Feature',
      geometry: { type: 'LineString', coordinates: coords },
      properties: {
        edge_id: `${city.slice(0, 3).toUpperCase()}-E${String(features.length).padStart(4, '0')}`,
        osm_type: osm,
        trong_pham_vi: trongPhamVi,
        predicted_aadt: pred,
        q10: pred === null ? null : Math.round(pred * (0.66 + rng.next() * 0.12)),
        q90: pred === null ? null : Math.round(pred * (1.2 + rng.next() * 0.28)),
        model_version: pred === null ? null : 'f1-cqr-mock'
      }
    });
  };

  // Ba vành đai, mỗi vành chia thành nhiều đoạn.
  for (const ring of [
    { r: 0.022, n: 18 },
    { r: 0.045, n: 24 },
    { r: 0.075, n: 30 }
  ]) {
    for (let i = 0; i < ring.n; i++) {
      const a0 = (2 * Math.PI * i) / ring.n;
      const a1 = (2 * Math.PI * (i + 1)) / ring.n;
      const am = (a0 + a1) / 2;
      pushEdge([at(ring.r, a0), at(ring.r * 1.03, am), at(ring.r, a1)], 'ring');
    }
  }

  // Tám trục hướng tâm, mỗi trục bốn đoạn.
  const radii = [0, 0.022, 0.045, 0.075, 0.105];
  for (let k = 0; k < 8; k++) {
    const angle = (2 * Math.PI * k) / 8 + 0.12;
    for (let j = 0; j < radii.length - 1; j++) {
      pushEdge([at(radii[j], angle), at(radii[j + 1], angle)], 'spoke');
    }
  }

  // Nhánh nhỏ nối vành đai.
  for (let i = 0; i < 24; i++) {
    const angle = rng.next() * 2 * Math.PI;
    const r = 0.018 + rng.next() * 0.065;
    const a2 = angle + (rng.next() - 0.5) * 0.18;
    pushEdge([at(r, angle), at(r + 0.012, a2)], 'local');
  }

  networkCache.set(city, features);
  return features;
}

const stationCache = new Map<string, BottleneckStationFeature[]>();

const stationVc = (p: BottleneckStationPropertiesLike): number | null =>
  p.co_den && p.vc_co_den !== null ? p.vc_co_den : p.vc_doan;

type BottleneckStationPropertiesLike = {
  co_den: boolean | null;
  vc_co_den: number | null;
  vc_doan: number | null;
};

/** V/C ở trạm (F8 M1) suy từ AADT mô phỏng, K và khả năng thông qua theo loại đường. */
function getBottleneckStations(city: string, year: number, m: CityDef): BottleneckStationFeature[] {
  const cacheKey = `${city}|${year}`;
  const cached = stationCache.get(cacheKey);
  if (cached) return cached;

  const geos = getGeo(city, m);
  const rng = createRng(`vc_${city}_${year}`);

  // Trung vị số làn theo loại đường của thành phố, dùng khi thiếu `lanes`.
  const lanesByType: Record<string, number[]> = {};
  for (const g of geos) {
    if (g.lanes !== null) (lanesByType[g.osm] ||= []).push(g.lanes);
  }
  const medianLanes = (osm: string): number => {
    const vals = (lanesByType[osm] || []).slice().sort((a, b) => a - b);
    return vals.length ? vals[Math.floor(vals.length / 2)] : 2;
  };

  const features: BottleneckStationFeature[] = [];
  for (let idx = 0; idx < geos.length; idx += 3) {
    const g = geos[idx];
    const lanesImputed = g.lanes === null;
    const lanes = g.lanes ?? medianLanes(g.osm);
    const capacity = lanes * (NETWORK_SAT_VPH[g.osm] || 1500);
    const aadt = Math.max(
      200,
      Math.round((BASE_AADT[g.osm] || 5000) * getCentreFactor(g, m) * Math.exp(rng.normal(0, 0.35)))
    );
    const k = 0.095 + rng.next() * 0.015;
    const peak = Math.round(k * aadt);
    const vcDoan = peak / capacity;
    const coDen = ['primary', 'secondary', 'tertiary'].includes(g.osm) && rng.next() < 0.55;

    features.push({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [g.lon, g.lat] },
      properties: {
        city,
        location_id: `${city.slice(0, 3).toUpperCase()}${String(g.i).padStart(5, '0')}`,
        year,
        metric_type: 'AADT',
        direction: 'both',
        flow_scope: rng.choiceWeighted(
          ['whole_road', 'one_direction', 'both_on_oneway_way', 'unknown'],
          [0.6, 0.25, 0.1, 0.05]
        ),
        osm_type: g.osm,
        edge_id: `${city.slice(0, 3).toUpperCase()}-E${String(g.i % 128).padStart(4, '0')}`,
        lanes_used: lanes,
        lanes_imputed: lanesImputed,
        capacity_vph: capacity,
        k: Number(k.toFixed(4)),
        peak_vph: peak,
        vc_doan: Number(vcDoan.toFixed(4)),
        co_den: coDen,
        vc_co_den: coDen ? Number((vcDoan / 0.45).toFixed(4)) : null,
        vc_rank_city: null,
        lon: g.lon,
        lat: g.lat
      }
    });
  }

  const sorted = [...features].sort(
    (a, b) => (stationVc(b.properties) ?? -1) - (stationVc(a.properties) ?? -1)
  );
  sorted.forEach((f, i) => {
    f.properties.vc_rank_city = i + 1;
  });

  stationCache.set(cacheKey, sorted);
  return sorted;
}

/** Nhân V/C và lưu lượng giờ cao điểm theo K người dùng chọn, giống /bottleneck/stations. */
function withK(features: BottleneckStationFeature[], k: number): BottleneckStationFeature[] {
  const scaled = features.map((f) => {
    const p = f.properties;
    const factor = p.k && p.k > 0 ? k / p.k : null;
    return {
      ...f,
      properties: {
        ...p,
        k,
        peak_vph: factor !== null && p.peak_vph !== null ? p.peak_vph * factor : p.peak_vph,
        vc_doan: factor !== null && p.vc_doan !== null ? p.vc_doan * factor : p.vc_doan,
        vc_co_den: factor !== null && p.vc_co_den !== null ? p.vc_co_den * factor : p.vc_co_den
      }
    };
  });
  const sorted = [...scaled].sort(
    (a, b) => (stationVc(b.properties) ?? -1) - (stationVc(a.properties) ?? -1)
  );
  sorted.forEach((f, i) => {
    f.properties.vc_rank_city = i + 1;
  });
  return sorted;
}

const cutCache = new Map<string, BottleneckCutFeature[]>();

/** Lát cắt nhỏ nhất mô phỏng (M2/M2b): cạnh và nút của hai cặp vùng. */
function getBottleneckCuts(city: string, m: CityDef): BottleneckCutFeature[] {
  const cached = cutCache.get(city);
  if (cached) return cached;

  const rng = createRng(`cuts_${city}`);
  const cx = m.center ? m.center[0] : 24.94;
  const cy = m.center ? m.center[1] : 60.17;
  const zones = [
    { id: 'trung_tam-vong_ngoai', horizontal: true },
    { id: 'bo_bac-bo_nam', horizontal: false }
  ];
  const features: BottleneckCutFeature[] = [];

  for (const zone of zones) {
    for (const bienThe of ['chi_doan', 'co_nut'] as const) {
      const nEdges = bienThe === 'co_nut' ? 3 : 4;
      for (let j = 0; j < nEdges; j++) {
        const offset = (j - (nEdges - 1) / 2) * 0.018;
        const coords: [number, number][] = zone.horizontal
          ? [
              [cx - 0.06, cy + offset],
              [cx, cy + offset * 0.7],
              [cx + 0.06, cy + offset]
            ]
          : [
              [cx + offset, cy - 0.055],
              [cx + offset * 0.8, cy],
              [cx + offset, cy + 0.055]
            ];
        features.push({
          type: 'Feature',
          geometry: { type: 'LineString', coordinates: coords },
          properties: {
            city,
            cut_id: `${zone.id}-${bienThe}-${j + 1}`,
            zone_pair: zone.id,
            bien_the: bienThe,
            edge_id: `${city.slice(0, 3).toUpperCase()}-CUT${j + 1}`,
            node_id: null,
            osm_type: zone.horizontal ? 'primary' : 'secondary',
            bridge: !zone.horizontal ? true : rng.next() < 0.2,
            tunnel: rng.next() < 0.1,
            capacity_vph: 3200 + Math.round(rng.next() * 2600),
            has_counter: rng.next() < 0.4,
            observed_peak_vph: rng.next() < 0.5 ? Math.round(1200 + rng.next() * 2400) : null
          }
        });
      }

      if (bienThe === 'co_nut') {
        for (let j = 0; j < 2; j++) {
          const nodeLon = cx + (zone.horizontal ? (j === 0 ? -0.03 : 0.03) : (j === 0 ? -0.012 : 0.012));
          const nodeLat = cy + (zone.horizontal ? 0.012 : (j === 0 ? -0.03 : 0.03));
          features.push({
            type: 'Feature',
            geometry: { type: 'Point', coordinates: [nodeLon, nodeLat] },
            properties: {
              city,
              cut_id: `${zone.id}-co_nut-node-${j + 1}`,
              zone_pair: zone.id,
              bien_the: 'co_nut',
              edge_id: null,
              node_id: `${city.slice(0, 3).toUpperCase()}-N${j + 1}`,
              osm_type: null,
              bridge: null,
              tunnel: null,
              capacity_vph: 2400 + Math.round(rng.next() * 1800),
              has_counter: false,
              observed_peak_vph: null
            }
          });
        }
      }
    }
  }

  cutCache.set(city, features);
  return features;
}

const nodeCache = new Map<string, BottleneckNodeFeature[]>();

/**
 * F8 M3: nút có đèn quanh tâm thành phố. Nút cổ chai ẩn là nút quá tải
 * (Y > 1 − L/C) trong khi mọi đoạn dẫn vào đều có V/C < 1.
 */
function getBottleneckNodes(city: string, m: CityDef): BottleneckNodeFeature[] {
  const cached = nodeCache.get(city);
  if (cached) return cached;

  const rng = createRng(`nodes_${city}`);
  const cx = m.center ? m.center[0] : 24.94;
  const cy = m.center ? m.center[1] : 60.17;
  const prefix = city.slice(0, 3).toUpperCase();
  const features: BottleneckNodeFeature[] = [];

  for (let i = 0; i < 8; i++) {
    const angle = (i / 8) * 2 * Math.PI + rng.next() * 0.25;
    const radius = 0.01 + rng.next() * 0.028;
    const lon = cx + radius * Math.cos(angle);
    const lat = cy + radius * 0.72 * Math.sin(angle);
    // 0, 1: nút cổ chai ẩn; 2, 3: chỉ "có thể"; còn lại: nút bình thường.
    const hidden = i === 0 || i === 1 ? 'chac' : i === 2 || i === 3 ? 'co_the' : null;
    const y = hidden === 'chac' ? 0.96 + rng.next() * 0.22 : hidden === 'co_the' ? 0.9 + rng.next() * 0.06 : 0.55 + rng.next() * 0.3;
    const measured = i === 0 || i === 4;

    features.push({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [lon, lat] },
      properties: {
        city,
        node_id: `${prefix}-HN${i + 1}`,
        node_type: i % 3 === 0 ? 'signalised' : 'roundabout',
        n_pha: 2 + Math.floor(rng.next() * 3),
        y_critical: Number(y.toFixed(3)),
        y_critical_q10: measured ? null : Number((y * (0.86 + rng.next() * 0.08)).toFixed(3)),
        max_vc_doan_vao: Number((0.55 + rng.next() * 0.4).toFixed(3)),
        nguon_luu_luong: measured ? 'do_that' : 'f1',
        nut_co_chai_an: hidden,
        lon,
        lat
      }
    });
  }

  features.sort(
    (a, b) => (b.properties.y_critical ?? -Infinity) - (a.properties.y_critical ?? -Infinity)
  );
  nodeCache.set(city, features);
  return features;
}

export const MockApi = {
  health(): HealthResponse {
    if (currentScenario === 'none') {
      return {
        status: 'ok',
        data_version: 'mock-v2',
        rows_loaded: 1600,
        cities_loaded: Object.keys(CITIES).length,
        model_loaded: true,
        capabilities: {
          traffic: true,
          eda: true,
          temporal: true,
          spatial: true,
          graph: true,
          predict: true,
          quality: true,
          network_aadt: true,
          context: true,
          bottleneck: true,
          bottleneck_nodes: true,
          placement: true
        },
        last_updated: null,
        pipeline_status: null,
        pipeline_run_id: null,
        new_data: null,
        data_fingerprint: null
      };
    }

    const runs = getPipelineHistory();
    const okRuns = runs.filter((r) => r.status === 'success');
    const lastOk = okRuns.length > 0 ? okRuns[okRuns.length - 1] : null;
    const latest = runs[runs.length - 1];

    return {
      status: 'ok',
      data_version: lastOk?.data?.fingerprint || 'mock-v2',
      data_fingerprint: lastOk?.data?.fingerprint || 'mock-v2',
      rows_loaded: POINT_COUNT * 4,
      cities_loaded: Object.keys(CITIES).length,
      model_loaded: true,
      capabilities: {
        traffic: true,
        eda: true,
        temporal: true,
        spatial: true,
        graph: true,
        predict: true,
        quality: true,
        network_aadt: true,
        context: true,
        bottleneck: true,
        bottleneck_nodes: true,
        placement: true
      },
      last_updated: lastOk ? lastOk.finished_at : null,
      pipeline_status: latest.status,
      pipeline_run_id: latest.run_id,
      new_data: lastOk?.new_data || null
    };
  },

  cities(): CityMeta[] {
    return Object.entries(CITIES).map(([c, m]) => ({
      city: c,
      country: m.country,
      year_min: m.y[0],
      year_max: getYearMax(c),
      n_locations: POINT_COUNT,
      metric_types: m.metrics,
      data_kinds: m.kinds,
      ml_label_ok_rate: 0.7,
      center: m.center,
      warning: m.warn
    }));
  },

  traffic(params: {
    city: string;
    year: number;
    metric_type?: string;
    flow_scope?: string | null;
    ml_only?: boolean;
    limit?: number;
  }): { data: TrafficRow[]; meta: { unit: string; total: number } } {
    const { city, year, metric_type, flow_scope, ml_only, limit = 5000 } = params;
    const m = CITIES[city];
    if (!m) {
      throw new MockHttpError(404, 'city_not_found', `city '${city}' not found`);
    }
    const metric = metric_type || m.metrics[0];
    const rng = createRng(`val_${city}_${year}_${metric}`);
    const geos = getGeo(city, m);
    let rows: TrafficRow[] = [];

    for (const g of geos) {
      const kind = rng.choice(m.kinds);
      const flags: string[] = [];
      if (rng.next() < 0.08) flags.push('carried_forward');
      if (city === 'Madrid' && rng.next() < 0.05) {
        flags.push(rng.choice(['same_value_copies', 'station_moved']));
      }

      const baseVal = BASE_AADT[g.osm] || 10000;
      // Lognormal multiplier around center
      const logn = Math.exp(rng.normal(0, 0.3));
      const factor = getCentreFactor(g, m);
      const val = Math.round(baseVal * logn * factor);

      const locId = `${city.slice(0, 3).toUpperCase()}${String(g.i).padStart(5, '0')}`;
      const flow = flow_scope || rng.choice(FLOW_SCOPES.slice(0, 2));

      rows.push({
        city,
        year,
        location_id: locId,
        direction: 'both',
        metric_type: metric,
        value: Math.max(1, val),
        unit: 'vehicles_per_day',
        data_kind: kind,
        flow_scope: flow,
        osm_type: g.osm,
        osm_lanes: g.lanes,
        osm_maxspeed: g.speed,
        osm_oneway_implied: g.oneway,
        osm_match_status: rng.choice(['matched', 'matched', 'matched', 'unmatched']),
        quality_flags: flags.length > 0 ? flags : null,
        ml_label_ok: rng.next() > 0.3,
        lon: g.lon,
        lat: g.lat
      });
    }

    if (ml_only) {
      rows = rows.filter((r) => r.ml_label_ok);
    }

    return {
      data: rows.slice(0, limit),
      meta: { unit: 'vehicles_per_day', total: rows.length }
    };
  },

  eda(params: { city: string; metric_type?: string; flow_scope?: string | null }): EdaItem[] {
    const { city, metric_type, flow_scope } = params;
    const trafficRes = this.traffic({ city, year: 2024, metric_type, flow_scope, limit: 5000 });
    const groups: Record<string, TrafficRow[]> = {};
    for (const r of trafficRes.data) {
      const key = r.osm_type ?? 'unknown';
      if (!groups[key]) groups[key] = [];
      groups[key].push(r);
    }

    const items: EdaItem[] = [];
    for (const [osm, rows] of Object.entries(groups)) {
      const vals = rows.map((r) => r.value).sort((a, b) => a - b);
      const n = vals.length;
      const min = vals[0];
      const max = vals[n - 1];
      const median = vals[Math.floor(n * 0.5)];
      const mean = vals.reduce((a, b) => a + b, 0) / n;
      const p10 = vals[Math.floor(n * 0.1)];
      const p90 = vals[Math.floor(n * 0.9)];
      const missingRate = rows.filter((r) => r.osm_lanes === null).length / n;
      const kinds: Record<string, number> = {};
      for (const r of rows) {
        kinds[r.data_kind] = (kinds[r.data_kind] || 0) + 1;
      }

      items.push({
        osm_type: osm,
        n,
        min,
        max,
        median,
        mean: Math.round(mean),
        p10,
        p90,
        missing_rate: Number(missingRate.toFixed(3)),
        data_kind_breakdown: kinds
      });
    }

    return items;
  },

  temporal(params: { city: string; metric_type?: string }): TemporalItem[] {
    const { city, metric_type } = params;
    const m = CITIES[city];
    if (!m) return [];
    const metric = metric_type || m.metrics[0];
    const rng = createRng(`temp_${city}_${metric}`);
    const rows: TemporalItem[] = [];
    let base: number | null = null;
    const yMax = getYearMax(city);

    let idx = 0;
    for (let y = m.y[0]; y <= yMax; y++) {
      const med = Math.round(9000 * (1 + 0.02 * idx) + rng.normal(0, 200));
      if (base === null) base = med;
      rows.push({
        city,
        metric_type: metric,
        year: y,
        n_locations: 300 + 5 * idx,
        median_value: med,
        mean_value: Math.round(med * 1.08),
        base_year_index: Number(((med / base) * 100).toFixed(1)),
        trend: 'increasing',
        theil_sen_slope: Number((180 + rng.normal(0, 10)).toFixed(1)),
        quality_flag: y < yMax ? null : 'latest_year_partial'
      });
      idx++;
    }
    return rows;
  },

  layer(name: 'clusters' | 'lisa' | 'graph', params: { city: string; year: number; limit?: number }) {
    const { city, year, limit = 5000 } = params;
    const m = CITIES[city];
    if (!m) throw new MockHttpError(404, 'city_not_found', `city ${city} not found`);
    const tables = getLayerTables(city, year);
    const geos = getGeo(city, m).slice(0, limit);

    return geos.map((g) => {
      const i = g.i;
      const baseProps: Record<string, any> = {
        location_id: `${city.slice(0, 3).toUpperCase()}${String(i).padStart(5, '0')}`,
        city,
        year,
        lon: g.lon,
        lat: g.lat
      };

      if (name === 'clusters') {
        baseProps.cluster_id = tables.lab[i];
        baseProps.cluster_method = 'kmeans';
      } else if (name === 'lisa') {
        baseProps.lisa_quadrant = tables.quad[i];
        baseProps.lisa_p_value = Number(tables.p[i].toFixed(4));
        baseProps.lisa_q_value = Number(tables.q[i].toFixed(4));
        baseProps.significance = tables.p[i] < 0.05;
      } else if (name === 'graph') {
        baseProps.betweenness = tables.btw[i];
        baseProps.degree = tables.deg[i];
        baseProps.closeness = tables.close[i];
        baseProps.density = tables.dens[i];
      }
      return baseProps;
    });
  },

  networkAadt(params: { city: string; limit?: number }) {
    const { city, limit = 5000 } = params;
    const m = CITIES[city];
    if (!m) throw new MockHttpError(404, 'city_not_found', `city ${city} not found`);
    const features = getNetworkEdges(city, m);
    return { features: features.slice(0, limit), total: features.length };
  },

  bottleneckStations(params: {
    city: string;
    year?: number | null;
    k?: number | null;
    limit?: number;
  }) {
    const { city, k = null, limit = 5000 } = params;
    const m = CITIES[city];
    if (!m) throw new MockHttpError(404, 'city_not_found', `city ${city} not found`);
    const year = params.year ?? getYearMax(city);
    let features = getBottleneckStations(city, year, m);
    if (k !== null) features = withK(features, k);
    return { features: features.slice(0, limit), total: features.length, k };
  },

  bottleneckCuts(params: { city: string; bien_the?: string | null; limit?: number }) {
    const { city, bien_the = null, limit = 5000 } = params;
    const m = CITIES[city];
    if (!m) throw new MockHttpError(404, 'city_not_found', `city ${city} not found`);
    const all = getBottleneckCuts(city, m);
    const rows = bien_the ? all.filter((f) => f.properties.bien_the === bien_the) : all;
    return { features: rows.slice(0, limit), total: rows.length };
  },

  bottleneckNodes(params: { city: string; limit?: number }) {
    const { city, limit = 5000 } = params;
    const m = CITIES[city];
    if (!m) throw new MockHttpError(404, 'city_not_found', `city ${city} not found`);
    const features = getBottleneckNodes(city, m);
    return { features: features.slice(0, limit), total: features.length };
  },

  modelSchema(): ModelSchema {
    const runs = getPipelineHistory();
    const ok = runs.filter((r) => r.status === 'success');
    const lastOk = ok.length > 0 ? ok[ok.length - 1] : null;

    return {
      model_version: lastOk?.model?.model_version || 'hgb-mock',
      target: 'AADT',
      target_unit: 'vehicles_per_day',
      data_version: lastOk?.data?.fingerprint || 'mock-v2',
      trained_at: '2026-11-17T03:20:10Z',
      fields: {
        city: { type: 'str', required: true, allowed: Object.keys(CITIES) },
        year: { type: 'int', required: true, min: 2015, max: 2025 },
        direction: { type: 'str', required: false, allowed: ['both'] },
        flow_scope: { type: 'str', required: true, allowed: FLOW_SCOPES },
        osm_type: { type: 'str', required: true, allowed: OSM_TYPES },
        osm_lanes: { type: 'float', required: false, min: 1, max: 8, unit: 'lanes' },
        osm_maxspeed: { type: 'float', required: false, min: 10, max: 130, unit: 'km/h' },
        osm_oneway_implied: { type: 'bool', required: false },
        lon: { type: 'float', required: true, min: -180.0, max: 180.0, unit: '°' },
        lat: { type: 'float', required: true, min: -90.0, max: 90.0, unit: '°' }
      }
    };
  },

  predict(body: PredictionRequest): PredictionResponse {
    const need: (keyof PredictionRequest)[] = ['city', 'year', 'osm_type', 'flow_scope', 'lon', 'lat'];
    const miss = need.filter((k) => body[k] === undefined || body[k] === null || body[k] === '');
    if (miss.length > 0) {
      throw new MockHttpError(422, 'invalid_prediction_input', `Thiếu các trường bắt buộc: ${miss.join(', ')}`);
    }

    const year = Number(body.year);
    if (year < 2015 || year > 2025) {
      throw new MockHttpError(422, 'invalid_prediction_input', 'year phải nằm trong khoảng 2015 đến 2025');
    }

    if (!OSM_TYPES.includes(body.osm_type)) {
      throw new MockHttpError(422, 'invalid_prediction_input', `osm_type phải thuộc: ${OSM_TYPES.join(', ')}`);
    }

    const baseVal = BASE_AADT[body.osm_type] || 10000;
    const lanes = body.osm_lanes !== null && body.osm_lanes !== undefined ? Number(body.osm_lanes) : 2;
    const pred = Math.round(baseVal * (1 + 0.1 * (lanes - 2)));

    const warns: string[] = [];
    if (!CITIES[body.city]) {
      warns.push('out_of_domain: city không có trong dữ liệu huấn luyện');
    }
    if (body.osm_maxspeed === null || body.osm_maxspeed === undefined) {
      warns.push('osm_maxspeed missing – độ tin cậy của dự báo thấp hơn');
    }

    return {
      predicted_aadt: pred,
      unit: 'vehicles_per_day',
      model_version: 'mock-rf-0.1',
      reference_interval: [Math.round(pred * 0.7), Math.round(pred * 1.3)],
      warnings: warns
    };
  },

  pipelineRuns(limit = 20): { runs: PipelineRun[]; total: number } {
    if (currentScenario === 'none') {
      return { runs: [], total: 0 };
    }
    const history = getPipelineHistory().slice().reverse(); // newest first
    return {
      runs: history.slice(0, limit),
      total: history.length
    };
  }
};

// ─── TI-3.2: Mock data cho Bối cảnh thành phố ───────────────────────────────
// Đặt sau MockApi để tái sử dụng helper CITIES đã có ở trên.

/** Tạo một ContextYear với giá trị mặc định null, override theo từng thành phố. */
function mkCtxYear(year: number, overrides: Partial<ContextYear> = {}): ContextYear {
  return {
    year,
    fuel_petrol_eur_l: null,
    fuel_diesel_eur_l: null,
    fuel_petrol_real: null,
    fuel_diesel_real: null,
    cars_stock: null,
    cars_per_1000: null,
    vehicles_scope: null,
    population: null,
    pop_scope: 'nuts3',
    gdp_meur: null,
    gdp_per_capita_real: null,
    gdp_scope: null,
    no2_mean_ugm3: null,
    no2_n_stations: null,
    rain_days_1mm: null,
    snow_days: null,
    temp_mean_c: null,
    stringency_mean: null,
    stringency_mean_workday: null,
    days_ge_70: null,
    holidays_workday: null,
    snapshot_date: '2026-11-01',
    ...overrides
  };
}

/** Tạo chuỗi TrafficIndex từ danh sách base_year_index (null = điểm bị bỏ qua trên biểu đồ). */
function mkTrafficIndex(yearFrom: number, indexes: (number | null)[]): TrafficIndexSeries[] {
  return [{
    metric_type: 'AADT',
    flow_scope: 'whole_road',
    points: indexes.map((idx, i) => ({
      year: yearFrom + i,
      base_year_index: idx,
      median: idx != null ? Math.round((idx / 100) * 25_000) : null,
      n_locations: idx != null ? 350 : null
    }))
  }];
}

// Dữ liệu tĩnh cho 5 thành phố — một số trường để null để kiểm tra "Chưa có"
const MOCK_CITY_CONTEXT_DATA: Record<string, CityContext> = {
  London: {
    city: 'London', country: 'United Kingdom',
    nuts2: 'UKI', nuts3: 'UKI3', uk_lad: 'E09000001', uk_itl3: 'TLI31',
    traffic_index: mkTrafficIndex(2015, [98, 101, 104, 108, 100, 68, 82, 92, 95, 97]),
    years: [
      mkCtxYear(2015, { fuel_petrol_eur_l: 1.47, fuel_diesel_eur_l: 1.52, fuel_petrol_real: 1.56, fuel_diesel_real: 1.61, cars_per_1000: 272, vehicles_scope: 'nuts3', population: 9_028_000, gdp_meur: 480_200, gdp_per_capita_real: 54_200, gdp_scope: 'nuts2', no2_mean_ugm3: 48.2, no2_n_stations: 14, rain_days_1mm: 109, temp_mean_c: 11.3, cars_stock: 2_457_000 }),
      mkCtxYear(2016, { fuel_petrol_eur_l: 1.39, fuel_diesel_eur_l: 1.44, fuel_petrol_real: 1.46, fuel_diesel_real: 1.51, cars_per_1000: 268, vehicles_scope: 'nuts3', population: 9_095_000, gdp_meur: 495_000, gdp_per_capita_real: 55_100, gdp_scope: 'nuts2', no2_mean_ugm3: 46.1, no2_n_stations: 14, rain_days_1mm: 115, temp_mean_c: 11.5, cars_stock: 2_438_000 }),
      mkCtxYear(2017, { fuel_petrol_eur_l: 1.52, fuel_diesel_eur_l: 1.57, fuel_petrol_real: 1.56, fuel_diesel_real: 1.61, cars_per_1000: 265, vehicles_scope: 'nuts3', population: 9_136_000, gdp_meur: 511_000, gdp_per_capita_real: 55_900, gdp_scope: 'nuts2', no2_mean_ugm3: 44.5, no2_n_stations: 14, rain_days_1mm: 101, temp_mean_c: 11.4, cars_stock: 2_421_000 }),
      mkCtxYear(2018, { fuel_petrol_eur_l: 1.60, fuel_diesel_eur_l: 1.65, fuel_petrol_real: 1.61, fuel_diesel_real: 1.66, cars_per_1000: 262, vehicles_scope: 'nuts3', population: 9_179_000, gdp_meur: 528_000, gdp_per_capita_real: 57_100, gdp_scope: 'nuts2', no2_mean_ugm3: 41.9, no2_n_stations: 15, rain_days_1mm: 98, temp_mean_c: 11.7, cars_stock: 2_404_000 }),
      mkCtxYear(2019, { fuel_petrol_eur_l: 1.57, fuel_diesel_eur_l: 1.62, fuel_petrol_real: 1.55, fuel_diesel_real: 1.60, cars_per_1000: 259, vehicles_scope: 'nuts3', population: 9_207_000, gdp_meur: 543_000, gdp_per_capita_real: 58_200, gdp_scope: 'nuts2', no2_mean_ugm3: 39.3, no2_n_stations: 15, rain_days_1mm: 103, temp_mean_c: 11.5, cars_stock: 2_382_000 }),
      mkCtxYear(2020, { fuel_petrol_eur_l: 1.28, fuel_diesel_eur_l: 1.33, fuel_petrol_real: 1.25, fuel_diesel_real: 1.30, cars_per_1000: 254, vehicles_scope: 'nuts3', population: 9_002_000, gdp_meur: 480_000, gdp_per_capita_real: 52_800, gdp_scope: 'nuts2', no2_mean_ugm3: 29.4, no2_n_stations: 15, rain_days_1mm: 118, temp_mean_c: 11.4, cars_stock: 2_310_000, stringency_mean: 55.3, stringency_mean_workday: 52.1 }),
      mkCtxYear(2021, { fuel_petrol_eur_l: 1.44, fuel_diesel_eur_l: 1.48, fuel_petrol_real: 1.38, fuel_diesel_real: 1.42, cars_per_1000: 252, vehicles_scope: 'nuts3', population: 9_050_000, gdp_meur: 497_000, gdp_per_capita_real: 54_100, gdp_scope: 'nuts2', no2_mean_ugm3: 32.1, no2_n_stations: 15, rain_days_1mm: 110, temp_mean_c: 11.6, cars_stock: 2_296_000, stringency_mean: 38.6, stringency_mean_workday: 35.2 }),
      mkCtxYear(2022, { fuel_petrol_eur_l: 1.86, fuel_diesel_eur_l: 1.98, fuel_petrol_real: 1.72, fuel_diesel_real: 1.83, cars_per_1000: 255, vehicles_scope: 'nuts3', population: 9_112_000, gdp_meur: 536_000, gdp_per_capita_real: 55_300, gdp_scope: 'nuts2', no2_mean_ugm3: 36.8, no2_n_stations: 15, rain_days_1mm: 97, temp_mean_c: 11.9, cars_stock: 2_321_000 }),
      mkCtxYear(2023, { fuel_petrol_eur_l: 1.72, fuel_diesel_eur_l: 1.81, fuel_petrol_real: 1.56, fuel_diesel_real: 1.64, cars_per_1000: 257, vehicles_scope: 'nuts3', population: 9_153_000, gdp_meur: 548_000, gdp_per_capita_real: 55_900, gdp_scope: 'nuts2', no2_mean_ugm3: 35.2, no2_n_stations: 16, rain_days_1mm: 104, temp_mean_c: 12.1, cars_stock: 2_348_000 }),
      // 2024: NO2 chưa có (cố ý null để kiểm tra "Chưa có")
      mkCtxYear(2024, { fuel_petrol_eur_l: 1.64, fuel_diesel_eur_l: 1.72, fuel_petrol_real: 1.46, fuel_diesel_real: 1.53, cars_per_1000: 254, vehicles_scope: 'nuts3', population: 9_190_000, gdp_meur: 561_000, gdp_per_capita_real: 56_500, gdp_scope: 'nuts2', no2_mean_ugm3: null, no2_n_stations: null, rain_days_1mm: 107, temp_mean_c: 12.2, cars_stock: 2_337_000 }),
    ]
  },
  Vienna: {
    city: 'Vienna', country: 'Austria',
    nuts2: 'AT13', nuts3: 'AT130', uk_lad: null, uk_itl3: null,
    traffic_index: mkTrafficIndex(2015, [96, 100, 103, 106, 100, 71, 85, 95, 97, 99]),
    years: [
      mkCtxYear(2015, { fuel_petrol_eur_l: 1.26, fuel_diesel_eur_l: 1.17, fuel_petrol_real: 1.26, fuel_diesel_real: 1.17, cars_per_1000: 390, vehicles_scope: 'nuts3', population: 1_841_000, gdp_meur: 91_200, gdp_per_capita_real: 49_500, gdp_scope: 'nuts3', no2_mean_ugm3: 36.1, no2_n_stations: 8, rain_days_1mm: 92, temp_mean_c: 11.1, cars_stock: 718_000 }),
      mkCtxYear(2016, { fuel_petrol_eur_l: 1.14, fuel_diesel_eur_l: 1.07, fuel_petrol_real: 1.14, fuel_diesel_real: 1.07, cars_per_1000: 388, vehicles_scope: 'nuts3', population: 1_868_000, gdp_meur: 93_500, gdp_per_capita_real: 50_100, gdp_scope: 'nuts3', no2_mean_ugm3: 35.4, no2_n_stations: 8, rain_days_1mm: 95, temp_mean_c: 11.3, cars_stock: 724_000 }),
      mkCtxYear(2017, { fuel_petrol_eur_l: 1.21, fuel_diesel_eur_l: 1.13, fuel_petrol_real: 1.19, fuel_diesel_real: 1.11, cars_per_1000: 391, vehicles_scope: 'nuts3', population: 1_889_000, gdp_meur: 96_800, gdp_per_capita_real: 51_200, gdp_scope: 'nuts3', no2_mean_ugm3: 34.8, no2_n_stations: 8, rain_days_1mm: 88, temp_mean_c: 11.5, cars_stock: 739_000 }),
      mkCtxYear(2018, { fuel_petrol_eur_l: 1.33, fuel_diesel_eur_l: 1.26, fuel_petrol_real: 1.28, fuel_diesel_real: 1.21, cars_per_1000: 393, vehicles_scope: 'nuts3', population: 1_902_000, gdp_meur: 100_100, gdp_per_capita_real: 52_600, gdp_scope: 'nuts3', no2_mean_ugm3: 33.5, no2_n_stations: 9, rain_days_1mm: 90, temp_mean_c: 12.0, cars_stock: 747_000 }),
      mkCtxYear(2019, { fuel_petrol_eur_l: 1.33, fuel_diesel_eur_l: 1.25, fuel_petrol_real: 1.27, fuel_diesel_real: 1.19, cars_per_1000: 394, vehicles_scope: 'nuts3', population: 1_919_000, gdp_meur: 103_400, gdp_per_capita_real: 53_900, gdp_scope: 'nuts3', no2_mean_ugm3: 32.4, no2_n_stations: 9, rain_days_1mm: 86, temp_mean_c: 11.8, cars_stock: 756_000 }),
      mkCtxYear(2020, { fuel_petrol_eur_l: 1.09, fuel_diesel_eur_l: 1.03, fuel_petrol_real: 1.05, fuel_diesel_real: 0.99, cars_per_1000: 390, vehicles_scope: 'nuts3', population: 1_911_000, gdp_meur: 94_000, gdp_per_capita_real: 49_100, gdp_scope: 'nuts3', no2_mean_ugm3: 23.8, no2_n_stations: 9, rain_days_1mm: 101, temp_mean_c: 11.4, cars_stock: 745_000, stringency_mean: 48.6, stringency_mean_workday: 45.2 }),
      mkCtxYear(2021, { fuel_petrol_eur_l: 1.24, fuel_diesel_eur_l: 1.18, fuel_petrol_real: 1.17, fuel_diesel_real: 1.11, cars_per_1000: 388, vehicles_scope: 'nuts3', population: 1_921_000, gdp_meur: 97_800, gdp_per_capita_real: 50_900, gdp_scope: 'nuts3', no2_mean_ugm3: 26.9, no2_n_stations: 9, rain_days_1mm: 93, temp_mean_c: 11.6, cars_stock: 745_000, stringency_mean: 32.1, stringency_mean_workday: 29.4 }),
      mkCtxYear(2022, { fuel_petrol_eur_l: 1.78, fuel_diesel_eur_l: 1.74, fuel_petrol_real: 1.57, fuel_diesel_real: 1.53, cars_per_1000: 390, vehicles_scope: 'nuts3', population: 1_942_000, gdp_meur: 105_200, gdp_per_capita_real: 51_200, gdp_scope: 'nuts3', no2_mean_ugm3: 29.5, no2_n_stations: 9, rain_days_1mm: 87, temp_mean_c: 12.2, cars_stock: 757_000 }),
      mkCtxYear(2023, { fuel_petrol_eur_l: 1.65, fuel_diesel_eur_l: 1.60, fuel_petrol_real: 1.46, fuel_diesel_real: 1.41, cars_per_1000: 388, vehicles_scope: 'nuts3', population: 1_966_000, gdp_meur: 108_600, gdp_per_capita_real: 51_900, gdp_scope: 'nuts3', no2_mean_ugm3: 28.1, no2_n_stations: 9, rain_days_1mm: 94, temp_mean_c: 12.3, cars_stock: 762_000 }),
      // 2024: GDP + giá thực chưa có
      mkCtxYear(2024, { fuel_petrol_eur_l: 1.57, fuel_diesel_eur_l: 1.52, fuel_petrol_real: null, fuel_diesel_real: null, cars_per_1000: 385, vehicles_scope: 'nuts3', population: 1_982_000, gdp_meur: null, gdp_per_capita_real: null, no2_mean_ugm3: null, no2_n_stations: null, rain_days_1mm: 90, temp_mean_c: 12.4, cars_stock: 762_000 }),
    ]
  },
  Madrid: {
    city: 'Madrid', country: 'Spain',
    nuts2: 'ES30', nuts3: 'ES300', uk_lad: null, uk_itl3: null,
    traffic_index: mkTrafficIndex(2018, [105, 100, 62, 81, 97, 100, null]),
    years: [
      mkCtxYear(2018, { fuel_petrol_eur_l: 1.28, fuel_diesel_eur_l: 1.21, fuel_petrol_real: 1.25, fuel_diesel_real: 1.18, cars_per_1000: 480, vehicles_scope: 'nuts3', population: 3_265_000, gdp_meur: 139_000, gdp_per_capita_real: 42_600, gdp_scope: 'nuts2', no2_mean_ugm3: 42.5, no2_n_stations: 11, rain_days_1mm: 56, temp_mean_c: 15.4, cars_stock: 1_567_000 }),
      mkCtxYear(2019, { fuel_petrol_eur_l: 1.31, fuel_diesel_eur_l: 1.23, fuel_petrol_real: 1.27, fuel_diesel_real: 1.19, cars_per_1000: 483, vehicles_scope: 'nuts3', population: 3_301_000, gdp_meur: 144_000, gdp_per_capita_real: 43_600, gdp_scope: 'nuts2', no2_mean_ugm3: 40.1, no2_n_stations: 11, rain_days_1mm: 61, temp_mean_c: 15.7, cars_stock: 1_595_000 }),
      mkCtxYear(2020, { fuel_petrol_eur_l: 1.07, fuel_diesel_eur_l: 1.01, fuel_petrol_real: 1.05, fuel_diesel_real: 0.99, cars_per_1000: 475, vehicles_scope: 'nuts3', population: 3_319_000, gdp_meur: 128_000, gdp_per_capita_real: 38_400, gdp_scope: 'nuts2', no2_mean_ugm3: 28.3, no2_n_stations: 11, rain_days_1mm: 72, temp_mean_c: 15.2, cars_stock: 1_577_000, stringency_mean: 51.8, stringency_mean_workday: 48.9 }),
      mkCtxYear(2021, { fuel_petrol_eur_l: 1.35, fuel_diesel_eur_l: 1.26, fuel_petrol_real: 1.28, fuel_diesel_real: 1.19, cars_per_1000: 479, vehicles_scope: 'nuts3', population: 3_332_000, gdp_meur: 136_000, gdp_per_capita_real: 40_800, gdp_scope: 'nuts2', no2_mean_ugm3: 32.6, no2_n_stations: 11, rain_days_1mm: 65, temp_mean_c: 15.5, cars_stock: 1_595_000, stringency_mean: 29.4, stringency_mean_workday: 26.7 }),
      mkCtxYear(2022, { fuel_petrol_eur_l: 1.76, fuel_diesel_eur_l: 1.69, fuel_petrol_real: 1.57, fuel_diesel_real: 1.51, cars_per_1000: 486, vehicles_scope: 'nuts3', population: 3_355_000, gdp_meur: 148_000, gdp_per_capita_real: 43_900, gdp_scope: 'nuts2', no2_mean_ugm3: 36.4, no2_n_stations: 12, rain_days_1mm: 54, temp_mean_c: 16.1, cars_stock: 1_631_000 }),
      mkCtxYear(2023, { fuel_petrol_eur_l: 1.63, fuel_diesel_eur_l: 1.57, fuel_petrol_real: 1.44, fuel_diesel_real: 1.38, cars_per_1000: 489, vehicles_scope: 'nuts3', population: 3_372_000, gdp_meur: 154_000, gdp_per_capita_real: 45_600, gdp_scope: 'nuts2', no2_mean_ugm3: null, no2_n_stations: null, rain_days_1mm: 59, temp_mean_c: 16.3, cars_stock: 1_649_000 }),
      // 2024: toàn bộ chưa có (TI cũng null)
      mkCtxYear(2024, {}),
    ]
  },
  Amsterdam: {
    city: 'Amsterdam', country: 'Netherlands',
    nuts2: 'NL32', nuts3: 'NL326', uk_lad: null, uk_itl3: null,
    traffic_index: mkTrafficIndex(2020, [null, 74, 88, 95, 97]),
    years: [
      mkCtxYear(2020, { fuel_petrol_eur_l: 1.52, fuel_diesel_eur_l: 1.26, fuel_petrol_real: 1.49, fuel_diesel_real: 1.23, cars_per_1000: 266, vehicles_scope: 'nuts3', population: 872_000, gdp_meur: 85_300, gdp_per_capita_real: 97_800, gdp_scope: 'nuts3', no2_mean_ugm3: 22.1, no2_n_stations: 6, rain_days_1mm: 128, temp_mean_c: 10.5, cars_stock: 231_000, stringency_mean: 42.1, stringency_mean_workday: 39.8 }),
      mkCtxYear(2021, { fuel_petrol_eur_l: 1.70, fuel_diesel_eur_l: 1.42, fuel_petrol_real: 1.61, fuel_diesel_real: 1.34, cars_per_1000: 262, vehicles_scope: 'nuts3', population: 879_000, gdp_meur: 88_700, gdp_per_capita_real: 100_900, gdp_scope: 'nuts3', no2_mean_ugm3: 25.7, no2_n_stations: 6, rain_days_1mm: 119, temp_mean_c: 10.7, cars_stock: 230_000, stringency_mean: 28.3, stringency_mean_workday: 25.4 }),
      mkCtxYear(2022, { fuel_petrol_eur_l: 2.28, fuel_diesel_eur_l: 2.07, fuel_petrol_real: 2.01, fuel_diesel_real: 1.83, cars_per_1000: 258, vehicles_scope: 'nuts3', population: 906_000, gdp_meur: 94_100, gdp_per_capita_real: 103_900, gdp_scope: 'nuts3', no2_mean_ugm3: 28.4, no2_n_stations: 6, rain_days_1mm: 109, temp_mean_c: 11.1, cars_stock: 233_000 }),
      mkCtxYear(2023, { fuel_petrol_eur_l: 2.01, fuel_diesel_eur_l: 1.78, fuel_petrol_real: 1.74, fuel_diesel_real: 1.54, cars_per_1000: 254, vehicles_scope: 'nuts3', population: 921_000, gdp_meur: 97_200, gdp_per_capita_real: 105_600, gdp_scope: 'nuts3', no2_mean_ugm3: 26.9, no2_n_stations: 6, rain_days_1mm: 121, temp_mean_c: 11.3, cars_stock: 233_000 }),
      mkCtxYear(2024, { fuel_petrol_eur_l: 1.95, fuel_diesel_eur_l: 1.74, population: 936_000, cars_per_1000: 249, vehicles_scope: 'nuts3', cars_stock: 233_000 }),
    ]
  },
  Helsinki: {
    city: 'Helsinki', country: 'Finland',
    nuts2: 'FI1B', nuts3: 'FI1B1', uk_lad: null, uk_itl3: null,
    traffic_index: mkTrafficIndex(2019, [100, 76, 85, 93, 95, null]),
    years: [
      mkCtxYear(2019, { fuel_petrol_eur_l: 1.60, fuel_diesel_eur_l: 1.42, cars_per_1000: 426, vehicles_scope: 'nuts3', population: 1_150_000, gdp_meur: 60_200, gdp_per_capita_real: 52_300, gdp_scope: 'nuts3', no2_mean_ugm3: 17.3, no2_n_stations: 4, rain_days_1mm: 115, snow_days: 68, temp_mean_c: 5.8, cars_stock: 489_000 }),
      mkCtxYear(2020, { fuel_petrol_eur_l: 1.35, fuel_diesel_eur_l: 1.21, cars_per_1000: 421, vehicles_scope: 'nuts3', population: 1_163_000, gdp_meur: 57_100, gdp_per_capita_real: 49_100, gdp_scope: 'nuts3', no2_mean_ugm3: 13.5, no2_n_stations: 4, rain_days_1mm: 123, snow_days: 72, temp_mean_c: 6.0, cars_stock: 489_000, stringency_mean: 38.4, stringency_mean_workday: 35.9 }),
      mkCtxYear(2021, { fuel_petrol_eur_l: 1.57, fuel_diesel_eur_l: 1.39, cars_per_1000: 419, vehicles_scope: 'nuts3', population: 1_176_000, gdp_meur: 59_800, gdp_per_capita_real: 50_800, gdp_scope: 'nuts3', no2_mean_ugm3: 14.9, no2_n_stations: 4, rain_days_1mm: 118, snow_days: 65, temp_mean_c: 5.9, cars_stock: 492_000, stringency_mean: 24.3, stringency_mean_workday: 22.1 }),
      mkCtxYear(2022, { fuel_petrol_eur_l: 2.11, fuel_diesel_eur_l: 1.98, cars_per_1000: 423, vehicles_scope: 'nuts3', population: 1_189_000, gdp_meur: 63_400, gdp_per_capita_real: 53_300, gdp_scope: 'nuts3', no2_mean_ugm3: null, no2_n_stations: null, rain_days_1mm: 110, snow_days: 61, temp_mean_c: 6.3, cars_stock: 503_000 }),
      mkCtxYear(2023, { fuel_petrol_eur_l: 1.86, fuel_diesel_eur_l: 1.74, cars_per_1000: 419, vehicles_scope: 'nuts3', population: 1_198_000, gdp_meur: 65_200, gdp_per_capita_real: 54_400, gdp_scope: 'nuts3', rain_days_1mm: 118, snow_days: 59, temp_mean_c: 6.5, cars_stock: 502_000 }),
      // 2024: TI null, nhiều trường chưa có
      mkCtxYear(2024, {}),
    ]
  }
};

/** Trả mock CityContext cho một thành phố. Nếu không có trả null. */
export function getMockCityContext(city: string): CityContext | null {
  return MOCK_CITY_CONTEXT_DATA[city] ?? null;
}
