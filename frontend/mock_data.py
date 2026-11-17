"""Mock mô phỏng HỢP ĐỒNG API Team 7 (envelope, mã lỗi, GeoJSON layer). Chỉ dùng khi USE_MOCK=1."""
import hashlib
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import numpy as np

_C = {  # dữ liệu ban đầu chỉ tới 2024; năm 2025 xuất hiện theo các đợt công bố (xem _year_max)
    "London": dict(country="United Kingdom", y=(2015, 2024), center=[-0.1276, 51.5072], metrics=["AADT", "TR_AADT", "2W_AADT"],
                   kinds=["observed", "provider_estimated"], warn="Một phần dữ liệu là provider_estimated"),
    "Madrid": dict(country="Spain", y=(2018, 2024), center=[-3.7038, 40.4168], metrics=["AADT"], kinds=["observed"], warn=None),
    "Amsterdam": dict(country="Netherlands", y=(2020, 2024), center=[4.9041, 52.3676], metrics=["AADT"], kinds=["modelled"],
                      warn="Modelled Traffic"),
    "Helsinki": dict(country="Finland", y=(2019, 2024), center=None, metrics=["AADT"], kinds=["proxy"], warn="Weekday Proxy"),
    "Vienna": dict(country="Austria", y=(2015, 2024), center=[16.3738, 48.2082], metrics=["AADT"], kinds=["observed"], warn=None),
}
_OSM = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential"]
_BASE = dict(motorway=60000, trunk=30000, primary=22000,
             secondary=11000, tertiary=6000, residential=1500)
_FLOWS = ["whole_road", "one_direction", "both_on_oneway_way", "unknown"]
_N = 600


class MockHttpError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.payload = status, {
            "error": {"code": code, "message": message, "details": {}}}


def _env(data):
    return {"api_version": "v1", "data_version": "mock-v2", "unit": "vehicles_per_day",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "data": data}


def _rng(*k):
    return np.random.default_rng(int(hashlib.md5("|".join(map(str, k)).encode()).hexdigest()[:8], 16))


def _city(p):
    c = p.get("city")
    if c not in _C:
        raise MockHttpError(404, "city_not_found", f"city '{c}' not found")
    return c, _C[c]


def _year(m, v):
    if v is None:
        return m["y"][1]
    y = int(v)
    if not 2015 <= y <= 2025:
        raise MockHttpError(400, "invalid_filter",
                            "year must be between 2015 and 2025")
    return y


def _geo(city, m):  # vị trí & thuộc tính tĩnh theo (city, i): ổn định giữa năm/metric
    r = _rng("geo", city)
    cx, cy = m["center"] or [24.94, 60.17]
    return [dict(i=i, lon=float(cx + r.normal(0, .06)), lat=float(cy + r.normal(0, .04)), osm=str(r.choice(_OSM, p=[.04, .06, .15, .2, .2, .35])),
                 lanes=None if r.random() < .15 else float(r.integers(1, 5)),
                 speed=None if r.random() < .2 else float(
                     r.choice([32.1868, 48.2802, 64.3737, 80.4672])),
                 oneway=bool(r.random() < .3)) for i in range(_N)]


def _centre_factor(g, m):
    """Hệ số theo khoảng cách tới trung tâm: tạo cụm AADT cao/thấp để LISA và cluster có cấu trúc."""
    cx, cy = m["center"] or [24.94, 60.17]
    return 0.25 + 3.0 * float(np.exp(-(np.hypot(g["lon"] - cx, g["lat"] - cy) / .045) ** 2))


def _traffic(p):
    city, m = _city(p)
    year = _year(m, p.get("year"))
    metric = p.get("metric_type") or m["metrics"][0]
    if metric not in m["metrics"]:
        raise MockHttpError(400, "invalid_filter",
                            f"metric_type {metric} not available for {city}")
    limit = int(p.get("limit") or 5000)
    if limit > 5000:
        raise MockHttpError(413, "limit_too_large", "limit must be <= 5000")
    flow = p.get("flow_scope")
    r, out = _rng("val", city, year, metric), []
    for g in _geo(city, m):
        kind = str(r.choice(m["kinds"]))
        fl = ["carried_forward"] if r.random() < .08 else []
        if city == "Madrid" and r.random() < .05:
            fl.append(str(r.choice(["same_value_copies", "station_moved"])))
        out.append(dict(city=city, year=year, location_id=f"{city[:3].upper()}{g['i']:05d}", direction="both", metric_type=metric,
                        value=float(_BASE[g["osm"]] * r.lognormal(0, .3) * _centre_factor(g, m)), unit="vehicles_per_day", data_kind=kind,
                        flow_scope=flow or str(r.choice(_FLOWS[:2])), osm_type=g["osm"], osm_lanes=g["lanes"], osm_maxspeed=g["speed"],
                        osm_oneway_implied=g["oneway"], osm_match_status=str(
                            r.choice(["matched", "matched", "matched", "unmatched"])),
                        quality_flags=",".join(fl) if fl else None, ml_label_ok=bool(r.random() > .3), lon=g["lon"], lat=g["lat"]))
    if str(p.get("ml_only")).lower() == "true":
        out = [x for x in out if x["ml_label_ok"]]
    return out[:limit]


@lru_cache(maxsize=64)
def _layer_tables(city, year):
    """Tính cluster / LISA / graph từ các điểm traffic của (city, year). Đây là MOCK mô phỏng, không phải kết quả Team 4–5."""
    m = _C[city]
    geo = _geo(city, m)
    rows = _traffic({"city": city, "year": year,
                    "metric_type": m["metrics"][0], "limit": 5000})
    lon, lat = np.array([g["lon"] for g in geo]), np.array(
        [g["lat"] for g in geo])
    x = np.log10([r["value"] for r in rows])
    n, rng = len(x), _rng("layers", city, year)
    d = np.linalg.norm(np.column_stack([lon, lat])[
                       :, None] - np.column_stack([lon, lat])[None], axis=2)
    np.fill_diagonal(d, np.inf)
    # 8 láng giềng gần nhất
    nn = np.argsort(d, axis=1)[:, :8]
    z = (x - x.mean()) / x.std()
    # cluster: k-means (5 cụm) trên vị trí + log AADT
    f = np.column_stack([(lon - lon.mean()) / lon.std(),
                        (lat - lat.mean()) / lat.std(), z])
    cen = f[rng.choice(n, 5, replace=False)]
    for _ in range(25):
        lab = np.argmin(((f[:, None] - cen[None]) ** 2).sum(2), axis=1)
        cen = np.array([f[lab == j].mean(0) if (lab == j).any()
                       else cen[j] for j in range(5)])
    # LISA: Moran địa phương, p-value bằng hoán vị, q-value theo Benjamini–Hochberg
    lag = z[nn].mean(1)
    stat = z * lag
    perm = z[rng.integers(0, n, size=(n, 99, 8))].mean(2) * z[:, None]
    p = (1 + (np.abs(perm) >= np.abs(stat)[:, None]).sum(1)) / 100
    order = np.argsort(p)
    q = np.empty(n)
    q[order] = np.minimum.accumulate(
        (p[order] * n / (np.arange(n) + 1))[::-1])[::-1].clip(max=1)
    quad = np.where(z > 0, np.where(lag > 0, "HH", "HL"),
                    np.where(lag > 0, "LH", "LL"))
    quad = np.where(p < .05, quad, "Not Significant")
    # graph (xấp xỉ): bậc theo đồ thị 4-NN đối xứng, closeness ~ mật độ láng giềng, betweenness ~ bậc × closeness
    adj = np.zeros((n, n), bool)
    adj[np.arange(n)[:, None], nn[:, :4]] = True
    adj |= adj.T
    deg = adj.sum(1)
    inv = 1 / d[np.arange(n)[:, None], nn].mean(1)
    close = inv / inv.max()
    btw = deg * close
    dens = (d < .02).sum(1)
    return dict(lab=lab, quad=quad, p=p, q=q, deg=deg, close=close, btw=btw / btw.max(), dens=dens / dens.max())


def _layer(t, p):
    city, m = _city(p)
    if p.get("year") is None:
        raise MockHttpError(400, "invalid_filter", "year is required")
    year = _year(m, p.get("year"))
    T, feats = _layer_tables(city, year), []
    for g in _geo(city, m)[:int(p.get("limit") or _N)]:
        i = g["i"]
        props = dict(
            location_id=f"{city[:3].upper()}{i:05d}", city=city, year=year)
        if t == "clusters":
            props.update(cluster_id=int(T["lab"][i]), cluster_method="kmeans")
        elif t == "lisa":
            props.update(lisa_quadrant=str(T["quad"][i]), lisa_p_value=float(T["p"][i]), lisa_q_value=float(T["q"][i]),
                         significance=bool(T["p"][i] < .05))
        else:
            props.update(betweenness=float(T["btw"][i]), degree=int(T["deg"][i]), closeness=float(T["close"][i]),
                         density=float(T["dens"][i]))
        feats.append({"type": "Feature", "geometry": {
                     "type": "Point", "coordinates": [g["lon"], g["lat"]]}, "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def _eda(p):
    rows = _traffic({**p, "limit": 5000})
    out = {}
    for x in rows:
        out.setdefault(x["osm_type"], []).append(x)
    res = []
    for k, v in out.items():
        vals = np.array([x["value"] for x in v])
        kinds = {}
        for x in v:
            kinds[x["data_kind"]] = kinds.get(x["data_kind"], 0) + 1
        res.append(dict(osm_type=k, n=len(v), min=float(vals.min()), median=float(np.median(vals)), mean=float(vals.mean()),
                        p10=float(np.percentile(vals, 10)), p90=float(np.percentile(vals, 90)),
                        missing_rate=float(np.mean([x["osm_lanes"] is None for x in v])), data_kind_breakdown=kinds))
    return res


def _temporal(p):
    city, m = _city(p)
    metric = p.get("metric_type") or m["metrics"][0]
    r, base, rows = _rng("t", city, metric), None, []
    for i, y in enumerate(range(m["y"][0], _year_max(city) + 1)):
        med = float(9000 * (1 + .02 * i) + r.normal(0, 200))
        base = base or med
        rows.append(dict(city=city, metric_type=metric, year=y, n_locations=int(300 + 5 * i), median_value=med,
                         base_year_index=med / base * 100, trend="increasing", theil_sen_slope=float(180 + r.normal(0, 10)),
                         quality_flag=None if y < _year_max(city) else "latest_year_partial"))
    return rows


def _predict(b):
    need = ("city", "year", "osm_type", "flow_scope", "lon", "lat")
    miss = [k for k in need if b.get(k) in (None, "")]
    if miss:
        raise MockHttpError(422, "invalid_prediction_input",
                            f"missing fields: {miss}")
    if not 2015 <= int(b["year"]) <= 2025:
        raise MockHttpError(422, "invalid_prediction_input",
                            "year must be between 2015 and 2025")
    if b["osm_type"] not in _OSM:
        raise MockHttpError(422, "invalid_prediction_input",
                            f"osm_type must be one of {_OSM}")
    v = _BASE[b["osm_type"]] * (1 + .1 * ((b.get("osm_lanes") or 2) - 2))
    warns = [] if b["city"] in _C else [
        "out_of_domain: city không có trong dữ liệu huấn luyện"]
    if b.get("osm_maxspeed") is None:
        warns.append("osm_maxspeed missing – độ tin cậy thấp hơn")
    return dict(predicted_aadt=round(v), unit="vehicles_per_day", model_version="mock-rf-0.1",
                reference_interval=[round(v * .7), round(v * 1.3)], warnings=warns)


def model_schema():
    """Giả lập model_schema.json theo 3B.5 (allowed/min/max do code train sinh từ dữ liệu train)."""
    ok = _last_success()
    return {"model_version": "hgb-mock", "target": "AADT", "target_unit": "vehicles_per_day",
            "data_version": ok["data"]["fingerprint"] if ok else "mock-v2", "trained_at": "2026-11-17T03:20:10Z", "fields": {
                "city": {"type": "str", "required": True, "allowed": list(_C)},
                "year": {"type": "int", "required": True, "min": 2015, "max": 2025},
                "direction": {"type": "str", "required": False, "allowed": ["both"]},
                "flow_scope": {"type": "str", "required": True, "allowed": _FLOWS},
                "osm_type": {"type": "str", "required": True, "allowed": _OSM},
                "osm_lanes": {"type": "float", "required": False, "min": 1, "max": 8, "unit": "lanes"},
                "osm_maxspeed": {"type": "float", "required": False, "min": 10, "max": 130, "unit": "km/h"},
                "osm_oneway_implied": {"type": "bool", "required": False},
                "lon": {"type": "float", "required": True, "min": -10.0, "max": 30.0},
                "lat": {"type": "float", "required": True, "min": 35.0, "max": 65.0}}}


# ---------------- Pipeline (mock theo 3B.3, 3B.4, 3B.6 của KE_HOACH_V3_1) ----------------
_STEPS = ["fetch", "lake_push", "parse", "quality_gate", "build",
          "eda", "temporal", "graph", "spatial", "train", "reload"]
_RELEASES = {1: [("Vienna", 70), ("Zurich", 212), ("Hamburg", 290),
                 ("Oslo", 509)], 2: [("London", 2045), ("Madrid", 5055)]}
_BASE_ROWS = 330000  # số minh họa
# MOCK_PIPELINE: history (mặc định: đợt 1, chạy lại, đợt 2) | acceptance / failed (thêm lần lỗi ở cổng chất lượng)
#                | no_new_data (lần mới nhất không có gì mới) | none (chưa chạy lần nào)


def _iso(dt):
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


@lru_cache(maxsize=8)
def _pipeline_history(scenario):
    specs = [("success", 1, "2026-11-16T03:15:00Z"), ("no_new_data", 1,
                                                      "2026-11-16T03:40:00Z"), ("success", 2, "2026-11-17T03:15:00Z")]
    if scenario in ("acceptance", "failed"):
        specs.append(("failed", 2, "2026-11-17T03:50:00Z"))
    elif scenario == "no_new_data":
        specs.append(("no_new_data", 2, "2026-11-17T03:50:00Z"))
    runs, rows_clean, mae_cur, ver_cur = [], _BASE_ROWS, None, None
    for status, release, start_text in specs:
        start = datetime.fromisoformat(start_text.replace("Z", "+00:00"))
        run_id = start.strftime("%Y%m%dT%H%M%SZ")
        r = _rng("pipeline", run_id)
        fail_at = _STEPS.index("quality_gate")
        steps = []
        for k, name in enumerate(_STEPS):
            msg = None
            if status == "success":
                if name == "spatial" and release == 1:
                    st_, msg, sec = "skipped", "no 2025 data for London, Madrid", 0.8
                else:
                    st_, sec = "success", float(r.uniform(2, 120))
            elif status == "no_new_data":
                st_, sec = ("success", float(r.uniform(8, 20))
                            ) if k == 0 else ("not_run", 0.0)
            elif k < fail_at:
                st_, sec = "success", float(r.uniform(2, 90))
            elif k == fail_at:
                st_, msg, sec = "failed", "1 file bị từ chối", float(
                    r.uniform(1, 5))
            else:
                st_, sec = "not_run", 0.0
            steps.append(dict(name=name, status=st_,
                         seconds=round(sec, 1), message=msg))
        finish = start + timedelta(seconds=sum(x["seconds"] for x in steps))
        new_data, data, model = [], None, None
        quality = dict(files_checked=0, files_rejected=0, problems=[])
        failed_step = error = None
        if status == "success":
            new_data = [dict(city=c, year=2025, layer1_rows=n)
                        for c, n in _RELEASES[release]]
            rows_clean += sum(n for _, n in _RELEASES[release])
            quality = dict(files_checked=len(new_data),
                           files_rejected=0, problems=[])
            data = dict(fingerprint=hashlib.sha256(str(rows_clean).encode()).hexdigest()[
                        :12], rows_clean=rows_clean, cities=35, year_max=2025)
            mae_new = {1: 912.4, 2: 871.9}[release]
            promoted = mae_cur is None or mae_new < mae_cur
            model = dict(trained=True, promoted=promoted, model_version=f"hgb-{run_id}" if promoted else ver_cur, mae_new=mae_new,
                         mae_current=mae_cur, reason="first_model" if mae_cur is None else ("better_mae" if promoted else "not_better"))
            if promoted:
                mae_cur, ver_cur = mae_new, f"hgb-{run_id}"
        elif status == "failed":
            failed_step, error = "quality_gate", "Vienna_2025.geojson: thiếu cột location_id; AADT âm ở 3 dòng"
            quality = dict(files_checked=4, files_rejected=1, problems=[
                {"file": "datasets/Austria/Vienna/treated/Vienna_2025.geojson", "problems": ["thiếu cột location_id", "AADT âm ở 3 dòng"]}])
        runs.append(dict(run_id=run_id, started_at=_iso(start), finished_at=_iso(finish), status=status, release=release,
                         failed_step=failed_step, error=error, steps=steps, new_data=new_data, quality=quality, data=data, model=model))
    return runs


def _scenario():
    return os.getenv("MOCK_PIPELINE", "history")


def _last_success():
    if _scenario() == "none":
        return None
    ok = [x for x in _pipeline_history(
        _scenario()) if x["status"] == "success"]
    return ok[-1] if ok else None


def _year_max(city):
    """Năm mới nhất của city = 2025 nếu một lần chạy thành công đã thêm (city, 2025); không thì theo dữ liệu ban đầu."""
    if _scenario() != "none":
        for run in _pipeline_history(_scenario()):
            if run["status"] == "success" and any(x["city"] == city and x["year"] == 2025 for x in run["new_data"]):
                return 2025
    return _C[city]["y"][1]


def _health_pipeline():
    ok = _last_success()
    if _scenario() == "none":
        return dict(last_updated=None, pipeline_status=None, pipeline_run_id=None, new_data=None, data_fingerprint=None)
    latest = _pipeline_history(_scenario())[-1]
    return dict(last_updated=ok["finished_at"] if ok else None, pipeline_status=latest["status"], pipeline_run_id=latest["run_id"],
                new_data=ok["new_data"] if ok else None, data_fingerprint=ok["data"]["fingerprint"] if ok else None,
                data_version=ok["data"]["fingerprint"] if ok else "mock-v2")


def _pipeline_runs(p):
    try:
        limit = int(p.get("limit", 20))
    except (TypeError, ValueError):
        limit = -1
    if not 1 <= limit <= 200:
        raise MockHttpError(400, "invalid_filter",
                            "limit must be between 1 and 200")
    runs = [] if _scenario() == "none" else _pipeline_history(
        _scenario())[::-1]  # mới nhất trước
    page = runs[:limit]
    return {**_env(page), "total": len(runs), "returned": len(page)}


def handle(method, path, params=None, body=None):
    """Trả payload (dict) hoặc raise MockHttpError. Mô phỏng routing /api/v1."""
    p = params or {}
    if path == "/health":
        return {"status": "ok", "data_version": "mock-v2", "rows_loaded": _N * 4, "cities_loaded": len(_C), "model_loaded": True,
                "capabilities": dict(traffic=True, eda=True, temporal=True, spatial=True, graph=True, predict=True),
                **_health_pipeline()}
    if path == "/pipeline/runs":
        return _pipeline_runs(p)
    if path == "/cities":
        return _env([dict(city=c, country=m["country"], year_min=m["y"][0], year_max=_year_max(c), n_locations=_N, metric_types=m["metrics"],
                          data_kinds=m["kinds"], ml_label_ok_rate=.7, center=m["center"], warning=m["warn"]) for c, m in _C.items()])
    if path == "/traffic" and method == "GET":
        return _env(_traffic(p))
    if path == "/stats/eda":
        _city(p)
        return _env(_eda(p))
    if path == "/stats/temporal":
        return _env(_temporal(p))
    if path.startswith("/layers/"):
        t = path.split("/")[-1]
        if t not in ("clusters", "lisa", "graph"):
            raise MockHttpError(404, "not_found", f"layer {t}")
        return _env(_layer(t, p))
    if path == "/predict" and method == "POST":
        return _env(_predict(body or {}))
    raise MockHttpError(404, "not_found", f"{method} {path}")
