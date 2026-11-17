"""API client (/api/v1). Tách khỏi UI. Lỗi luôn raise ApiError(code=...) theo hợp đồng, không trả [] giả."""
import json
import requests
import config
import mock_data


class ApiError(Exception):
    """code: mã lỗi API (invalid_filter, city_not_found, limit_too_large, invalid_prediction_input,
    artifact_unavailable, model_not_loaded, internal_error) hoặc 'connection' / 'http_<status>'."""

    def __init__(self, code, message, status=None, details=None):
        super().__init__(message)
        self.code, self.status, self.details = code, status, details or {}


def _clean(params):
    out = {}
    for k, v in (params or {}).items():
        if v is None or v is False:
            continue
        out[k] = "true" if v is True else v
    return out


def _send(method, path, params=None, body=None):
    params = _clean(params)
    if config.USE_MOCK:
        try:
            return mock_data.handle(method, path, params, body)
        except mock_data.MockHttpError as e:
            payload, status = e.payload, e.status
    else:
        url = f"{config.API_URL}{path}"
        try:
            r = requests.request(method, url, params=params,
                                 json=body, timeout=config.TIMEOUT_S)
        except requests.RequestException as e:
            raise ApiError(
                "connection", f"Không kết nối được {url}: {e}") from e
        status = r.status_code
        try:
            payload = r.json()
        except ValueError:
            payload = None
        if status < 400:
            if payload is None:
                raise ApiError(
                    "internal_error", f"Response không phải JSON: {r.text[:200]}", status)
            return payload
    err = payload.get("error", {}) if isinstance(payload, dict) else {}
    raise ApiError(err.get("code") or f"http_{status}", err.get(
        "message") or f"HTTP {status}", status, err.get("details"))


def _data(payload):
    """Tách envelope {api_version, data_version, generated_at, unit, data}."""
    if not isinstance(payload, dict) or "data" not in payload:
        raise ApiError("internal_error",
                       "Response thiếu trường 'data' theo hợp đồng API")
    return payload["data"], {k: v for k, v in payload.items() if k != "data"}


def _flags(v):  # quality_flags: chuỗi (có thể phân tách bằng dấu phẩy) hoặc null
    if v is None:
        return []
    return [x.strip() for x in v.replace(";", ",").split(",") if x.strip()] if isinstance(v, str) else list(v)


def health():
    return _send("GET", "/health")


def cities():
    return _data(_send("GET", "/cities"))[0]


def traffic(f, limit=config.DEFAULT_POINT_LIMIT, geometry_mode="point"):
    data, meta = _data(_send("GET", "/traffic", {**f, "limit": min(
        limit, config.HARD_LIMIT), "geometry_mode": geometry_mode}))
    for r in data:
        r["quality_flags"] = _flags(r.get("quality_flags"))
    return data, meta


def eda(f):
    return _data(_send("GET", "/stats/eda", {k: f[k] for k in ("city", "metric_type", "flow_scope")}))[0]


def temporal(f):
    return _data(_send("GET", "/stats/temporal", {k: f[k] for k in ("city", "metric_type")}))[0]


def layer(name, f, limit=config.DEFAULT_POINT_LIMIT):
    """name: clusters | lisa | graph. Trả list thuộc tính (lon/lat lấy từ geometry Point nếu có)."""
    data, _ = _data(_send("GET", f"/layers/{name}", {
                    "city": f["city"], "year": f["year"], "limit": min(limit, config.HARD_LIMIT)}))
    feats = data.get("features", []) if isinstance(data, dict) else data
    out = []
    for it in feats:
        if isinstance(it, dict) and it.get("type") == "Feature":
            props = dict(it.get("properties") or {})
            g = it.get("geometry") or {}
            if g.get("type") == "Point":
                props.setdefault("lon", g["coordinates"][0])
                props.setdefault("lat", g["coordinates"][1])
            out.append(props)
        else:
            out.append(dict(it))
    return out


def model_schema():
    if config.USE_MOCK:
        return mock_data.model_schema()
    try:
        with open(config.MODEL_SCHEMA_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        raise ApiError("artifact_unavailable",
                       f"Không đọc được model_schema.json ({config.MODEL_SCHEMA_PATH}): {e}") from e


def predict(body):
    data, meta = _data(_send("POST", "/predict", body=body))
    return {**meta, **data} if isinstance(data, dict) else {"data": data, **meta}


def pipeline_runs(limit=20):
    """GET /pipeline/runs: trả {'runs': [...mới nhất trước], 'total': tổng số lần chạy}."""
    payload = _send("GET", "/pipeline/runs", {"limit": limit})
    data, _ = _data(payload)
    return {"runs": data, "total": payload.get("total", len(data))}
