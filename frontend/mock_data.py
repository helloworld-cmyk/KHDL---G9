"""Mock mô phỏng HỢP ĐỒNG API Team 7 (envelope, mã lỗi, GeoJSON layer). Chỉ dùng khi USE_MOCK=1."""
import hashlib
from datetime import datetime, timezone
from functools import lru_cache
import numpy as np

_C = {
    "London": dict(country="United Kingdom", y=(2015, 2025), center=[-0.1276, 51.5072], metrics=["AADT", "TR_AADT", "2W_AADT"],
                   kinds=["observed", "provider_estimated"], warn="Một phần dữ liệu là provider_estimated"),
    "Madrid": dict(country="Spain", y=(2018, 2025), center=[-3.7038, 40.4168], metrics=["AADT"], kinds=["observed"], warn=None),
    "Amsterdam": dict(country="Netherlands", y=(2020, 2025), center=[4.9041, 52.3676], metrics=["AADT"], kinds=["modelled"],
                      warn="Modelled Traffic"),
    "Helsinki": dict(country="Finland", y=(2019, 2025), center=None, metrics=["AADT"], kinds=["proxy"], warn="Weekday Proxy"),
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
    for i, y in enumerate(range(m["y"][0], m["y"][1] + 1)):
        med = float(9000 * (1 + .02 * i) + r.normal(0, 200))
        base = base or med
        rows.append(dict(city=city, metric_type=metric, year=y, n_locations=int(300 + 5 * i), median_value=med,
                         base_year_index=med / base * 100, trend="increasing", theil_sen_slope=float(180 + r.normal(0, 10)),
                         quality_flag=None if y < m["y"][1] else "latest_year_partial"))
    return rows


def _predict(b):
    need = ("city", "osm_type", "flow_scope", "lon", "lat")
    miss = [k for k in need if b.get(k) in (None, "")]
    if miss:
        raise MockHttpError(422, "invalid_prediction_input",
                            f"missing fields: {miss}")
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
    """Giả lập file model_schema.json (cấu trúc thật do Team 6 quyết định)."""
    return {"model_version": "mock-rf-0.1", "target_unit": "vehicles_per_day", "fields": {
        "city": {"type": "str", "required": True, "allowed": list(_C)},
        "osm_type": {"type": "str", "required": True, "allowed": _OSM},
        "osm_lanes": {"type": "float", "required": False, "min": 1, "max": 8, "unit": "lanes"},
        "osm_maxspeed": {"type": "float", "required": False, "min": 10, "max": 130, "unit": "km/h"},
        "osm_oneway_implied": {"type": "bool", "required": False},
        "flow_scope": {"type": "str", "required": True, "allowed": _FLOWS},
        "lon": {"type": "float", "required": True, "min": -10.0, "max": 30.0},
        "lat": {"type": "float", "required": True, "min": 35.0, "max": 65.0}}}


def handle(method, path, params=None, body=None):
    """Trả payload (dict) hoặc raise MockHttpError. Mô phỏng routing /api/v1."""
    p = params or {}
    if path == "/health":
        return {"status": "ok", "data_version": "mock-v2", "rows_loaded": _N * 4, "cities_loaded": len(_C), "model_loaded": True,
                "capabilities": dict(traffic=True, eda=True, temporal=True, spatial=True, graph=True, predict=True)}
    if path == "/cities":
        return _env([dict(city=c, country=m["country"], year_min=m["y"][0], year_max=m["y"][1], n_locations=_N, metric_types=m["metrics"],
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
