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
  PipelineStep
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
  primary: 22000,
  secondary: 11000,
  tertiary: 6000,
  residential: 1500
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

export const MockApi = {
  health(): HealthResponse {
    if (currentScenario === 'none') {
      return {
        status: 'ok',
        data_version: 'mock-v2',
        rows_loaded: 1600,
        cities_loaded: Object.keys(CITIES).length,
        model_loaded: true,
        capabilities: { traffic: true, eda: true, temporal: true, spatial: true, graph: true, predict: true },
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
        predict: true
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
      if (!groups[r.osm_type]) groups[r.osm_type] = [];
      groups[r.osm_type].push(r);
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
