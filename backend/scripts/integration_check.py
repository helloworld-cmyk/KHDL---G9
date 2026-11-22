"""Integration checks on the real data, through the HTTP layer (app with its startup lifespan).

    python -m backend.scripts.integration_check

Data source as for the server (Settings.from_env): the repository root, TEAM7_DATA_ROOT, or the
release current.json of bucket serve points to when S3_* is set (then data_fingerprint must
match current.json). The parquet is read again here with pyarrow only (not through
backend.loaders), so the record comparison does not check the backend against itself. Prints
Markdown; writes nothing.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
from fastapi.testclient import TestClient

from backend.config import API_PREFIX, LOGICAL_KEY, Settings
from backend.main import create_app

PARQUET = Path("harmonized_traffic_data") / "traffic_clean.parquet"
EDA = Path("outputs") / "eda" / "eda_summary.json"
# Stage 3 endpoints (plan 7.9) with a city of round 1 (Paris for F8 M3): 200 once integrated,
# before that 503 with a reason (not_integrated, not_found, data_version_mismatch, ...).
EXTENSION_CHECKS = [("/quality/stations", {"city": "Zurich", "year": 2025}), ("/quality/cities", {}),
                    ("/layers/network-aadt", {"city": "Vienna"}), ("/context/cities", {"city": "Vienna"}),
                    ("/bottleneck/stations", {"city": "Vienna"}), ("/bottleneck/cuts", {"city": "Vienna"}),
                    ("/bottleneck/nodes", {"city": "Paris"}), ("/placement/allocation", {"city": "Vienna", "n": 10}),
                    ("/placement/candidates", {"city": "Vienna"})]
POINT_FIELDS = ("city", "year", "location_id", "direction", "metric_type", "value", "data_kind", "flow_scope",
                "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied", "osm_match_status",
                "osm_download_date", "months_covered", "coverage_known", "quality_flags", "ml_label_ok", "lon", "lat")
FULL_FIELDS = ("country", "location_id_kind", "flow_scope_source", "osmid", "osm_name", "osm_oneway",
               "n_valid_days", "n_expected_days", "s85", "savg", "tr_pct", "tr_savg", "tr_s85")
PREDICT_BODY = {"city": "London", "year": 2024, "osm_type": "primary", "osm_lanes": 2, "osm_maxspeed": 50,
                "osm_oneway_implied": False, "flow_scope": "whole_road", "lon": -0.12, "lat": 51.50}

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, evidence: str) -> None:
    results.append((name, bool(ok), evidence))


def _source_value(value):
    """Parquet value as the API must show it: missing (None, NaN, pd.NA, Inf) -> None, never 0."""
    if value is None or value is pd.NA or (isinstance(value, float) and not math.isfinite(value)):
        return None
    return value.item() if hasattr(value, "item") else value


def _pick_rows(frame):
    """Five or more varied source rows: provider_estimated, nulls, AAWT_as_AADT, proxy, modelled,
    a duplicate_key pair and a partial year."""
    flags = frame["quality_flags"].fillna("")
    picks = {
        "London 18066 AADT (mẫu spec 5.3, provider_estimated)":
            (frame.city == "London") & (frame.year == 2025) & (frame.location_id == "18066") & (frame.metric_type == "AADT"),
        "London 16012 AADT (no_candidate, OSM null)":
            (frame.city == "London") & (frame.year == 2025) & (frame.location_id == "16012") & (frame.metric_type == "AADT"),
        "Stockholm AAWT_as_AADT (dòng Totalt)":
            (frame.city == "Stockholm") & (frame.year == 2024) & flags.str.contains("source_total_of_directions"),
        "Helsinki AADT_weekday_proxy (proxy)":
            (frame.city == "Helsinki") & (frame.year == 2024) & (frame.metric_type == "AADT_weekday_proxy"),
        "Marseille AADT_modelled (modelled, geometry_derived)":
            (frame.city == "Marseille") & (frame.metric_type == "AADT_modelled") & ~flags.str.contains("duplicate_key"),
        "Madrid AADT trùng khóa (duplicate_key)":
            (frame.city == "Madrid") & (frame.year == 2025) & (frame.metric_type == "AADT") & flags.str.contains("duplicate_key"),
        "Milan 2024 (partial_year_jan_nov, months_covered)":
            (frame.city == "Milan") & (frame.year == 2024) & flags.str.contains("partial_year_jan_nov"),
    }
    # a release of an early round lacks some of these rows (no 2025 yet): they are skipped
    return {label: frame[mask].iloc[0] for label, mask in picks.items() if mask.any()}


def compare_records(client: TestClient, frame) -> list[str]:
    lines = ["| Bản ghi | Khóa | Số dòng parquet | Số dòng API | Trường lệch |", "|---|---|---|---|---|"]
    all_ok = True
    for label, row in _pick_rows(frame).items():
        key = {k: row[k] for k in LOGICAL_KEY}
        source = frame[(frame.city == row.city) & (frame.year == row.year) & (frame.location_id == row.location_id)
                       & (frame.direction == row.direction) & (frame.metric_type == row.metric_type)]
        eps = 1e-7
        response = client.get(f"{API_PREFIX}/traffic", params={
            "city": row.city, "year": int(row.year), "metric_type": row.metric_type, "geometry_mode": "full",
            "bbox": f"{row.lon - eps},{row.lat - eps},{row.lon + eps},{row.lat + eps}", "limit": 5000})
        api = [r for r in response.json()["data"]
               if (r["location_id"], r["direction"]) == (row.location_id, row.direction)]
        mismatches = []
        if response.status_code != 200 or len(api) != len(source):
            mismatches.append(f"HTTP {response.status_code}, {len(api)} vs {len(source)} dòng")
        for (_, src), rec in zip(source.iterrows(), api):
            for field in POINT_FIELDS + FULL_FIELDS:
                if _source_value(src[field]) != rec[field]:
                    mismatches.append(f"{field}: parquet={src[field]!r} api={rec[field]!r}")
            if rec["unit"] != "vehicles_per_day":
                mismatches.append(f"unit={rec['unit']}")
        all_ok &= not mismatches
        key_text = ", ".join(f"{k}={v}" for k, v in key.items())
        lines.append(f"| {label} | {key_text} | {len(source)} | {len(api)} | {'; '.join(mismatches) or 'không'} |")
    check("Đối chiếu ≥ 5 bản ghi API với parquet (mọi trường point + full)", all_ok, "xem bảng đối chiếu")
    return lines


def _served_or_explained(response) -> tuple[bool, str]:
    """200 with data, or 503 artifact_unavailable / model_not_loaded naming why."""
    body = response.json()
    error = body.get("error", {})
    details = error.get("details", {})
    reasons = [f"{a['name']}:{a['reason']}" for a in details.get("artifacts", [])] or (
        [details["reason"]] if "reason" in details else [])
    if response.status_code == 200 and "data" in body:
        size = body.get("total", len(body["data"]) if isinstance(body["data"], list) else 1)
        return True, f"HTTP 200, {size} mục"
    ok = response.status_code == 503 and error.get("code") in ("artifact_unavailable", "model_not_loaded") \
        and bool(reasons)
    return ok, f"HTTP {response.status_code} {error.get('code')} {reasons}"


def main() -> int:
    settings = Settings.from_env()
    with TestClient(create_app(settings)) as client:
        store = client.app.state.store
        release = store.release
        root = settings.root if release is None else settings.s3.cache_dir / release.release_id
        frame = pq.read_table(root / PARQUET).to_pandas()  # independent read, geometry left as WKB
        get = lambda path, **params: client.get(f"{API_PREFIX}{path}", params=params)  # noqa: E731

        health = get("/health")
        h = health.json()
        check("GET /health -> 200", health.status_code == 200,
              f"status={h['status']}, rows_loaded={h['rows_loaded']}, cities_loaded={h['cities_loaded']}, "
              f"model_loaded={h['model_loaded']}, missing={[m['name'] + ':' + m['reason'] for m in h['missing_artifacts']]}")
        if release is not None:
            check("data_fingerprint của /health khớp current.json (plan 6.8)",
                  h["data_fingerprint"] == release.data_version,
                  f"release {release.release_id}: {h['data_fingerprint']} vs {release.data_version}")
        check("rows_loaded khớp parquet", h["rows_loaded"] == len(frame), f"{h['rows_loaded']} vs {len(frame)}")
        fields = {k: h.get(k, "THIẾU") for k in ("last_updated", "pipeline_status", "pipeline_run_id", "new_data")}
        check("GET /health có 4 trường pipeline (plan 3B.6)", "THIẾU" not in fields.values(), str(fields))
        runs = get("/pipeline/runs", limit=5)
        body = runs.json()
        check("GET /pipeline/runs -> 200 (rỗng khi chưa chạy) hoặc 503 có lý do",
              (runs.status_code == 200 and 0 <= body["returned"] <= min(5, body["total"]))
              or (runs.status_code == 503 and body["error"]["code"] == "artifact_unavailable"),
              f"HTTP 200, total={body['total']}, returned={body['returned']}" if runs.status_code == 200
              else f"HTTP {runs.status_code} {body['error']['details']}")
        schema = get("/model/schema")
        check("GET /model/schema -> 200 khi có model, 503 model_not_loaded khi chưa",
              schema.status_code == 200 if h["capabilities"]["predict"]
              else schema.status_code == 503 and schema.json()["error"]["code"] == "model_not_loaded",
              f"HTTP {schema.status_code}")

        cities = get("/cities")
        names = [c["city"] for c in cities.json()["data"]]
        check("GET /cities -> 200, 35 thành phố", cities.status_code == 200 and len(names) == 35
              and set(names) == set(frame.city), f"{len(names)} thành phố, khớp tập city của parquet: {set(names) == set(frame.city)}")

        london = get("/traffic", city="London", year=2025)
        body = london.json()
        expected = int(((frame.city == "London") & (frame.year == 2025)).sum())
        check("GET /traffic?city=London&year=2025 -> 200", london.status_code == 200 and body["total"] == expected,
              f"total={body['total']} (parquet {expected}), returned={body['returned']}, truncated={body['truncated']}, "
              f"unit={body['unit']}")

        # Team 2: every London row equals the file, read again here with json only
        if not h["capabilities"]["eda"]:  # e.g. a 2A release, before the analysis steps exist
            check("GET /stats/eda -> 503 có lý do khi chưa có eda_summary.json",
                  *_served_or_explained(get("/stats/eda", city="London")))
        else:
            eda_file = json.loads((root / EDA).read_text(encoding="utf-8"))
            london_rows = [r for r in eda_file["by_city_road_type"] if r["city"] == "London"]
            eda = get("/stats/eda", city="London")
            check("GET /stats/eda?city=London -> 200, khớp eda_summary.json từng trường",
                  eda.status_code == 200 and eda.json()["data"] == london_rows,
                  f"HTTP {eda.status_code}, {len(eda.json().get('data', []))} dòng API vs {len(london_rows)} dòng file, "
                  f"data_version file {eda_file['data_version']} = parquet {h['data_fingerprint']}: "
                  f"{eda_file['data_version'] == h['data_fingerprint']}")
            filtered = get("/stats/eda", city="Madrid", metric_type="AAWT", flow_scope="whole_road").json()["data"]
            expected = [r for r in eda_file["by_city_road_type"]
                        if (r["city"], r["metric_type"], r["flow_scope"]) == ("Madrid", "AAWT", "whole_road")]
            check("GET /stats/eda có lọc metric_type + flow_scope khớp file", filtered == expected,
                  f"Madrid AAWT whole_road: {len(filtered)} dòng API vs {len(expected)} dòng file")
            absent = get("/stats/eda", city="Amsterdam")
            check("GET /stats/eda?city=Amsterdam -> 404 not_found (Team 2 không có thống kê)",
                  absent.status_code == 404 and absent.json()["error"]["code"] == "not_found",
                  f"HTTP {absent.status_code}, available = {len(absent.json()['error']['details']['available'])} thành phố")

        for path, params in [
            ("/stats/temporal", {"city": "London"}),
            ("/layers/clusters", {"city": "London", "year": 2025}),
            ("/layers/lisa", {"city": "London", "year": 2025}),
            ("/layers/graph", {"city": "Zurich", "year": 2025}),
        ]:
            r = get(path, **params)
            err = r.json().get("error", {})
            reasons = [f"{a['name']}:{a['reason']}" for a in err.get("details", {}).get("artifacts", [])]
            integrated = r.status_code == 200 and "data" in r.json()
            unavailable = (r.status_code == 503 and err.get("code") == "artifact_unavailable"
                           and bool(reasons))
            evidence = (f"HTTP {r.status_code}, {len(r.json().get('data') or [])} mục" if integrated
                        else f"HTTP {r.status_code} {err.get('code')} {reasons}")
            check(f"GET {path} -> 200 hoặc 503 có lý do", integrated or unavailable, evidence)
        predict = client.post(f"{API_PREFIX}/predict", json=PREDICT_BODY)
        err = predict.json().get("error", {})
        reasons = [f"{a['name']}:{a['reason']}" for a in err.get("details", {}).get("artifacts", [])]
        if predict.status_code == 200:
            data = predict.json()["data"]
            evidence = (f"HTTP 200, predicted_aadt={data['predicted_aadt']:.0f}, model_version={data['model_version']}, "
                        f"out_of_domain={data['out_of_domain']}, warnings={data['warnings']}")
        else:
            evidence = f"HTTP {predict.status_code} {err.get('code')} {reasons}"
        check("POST /predict -> 200 hoặc 503 model_not_loaded có lý do",
              predict.status_code == 200 or (predict.status_code == 503 and err.get("code") == "model_not_loaded"
                                             and bool(reasons)), evidence)
        for path, params in EXTENSION_CHECKS:
            check(f"GET {path} (giai đoạn 3) -> 200 hoặc 503 có lý do", *_served_or_explained(get(path, **params)))

        # No mixing of city / year / metric_type, unit everywhere
        mixed = []
        for city, year, metric in [("London", 2025, "AADT"), ("Madrid", 2024, "AAWT"), ("Stockholm", 2020, "AAWT_as_AADT"),
                                   ("Helsinki", 2019, "AADT_weekday_proxy"), ("Amsterdam", 2019, "AADT_modelled"),
                                   ("Vienna", 2023, "TR_AAWT")]:
            data = get("/traffic", city=city, year=year, metric_type=metric).json()["data"]
            combos = {(r["city"], r["year"], r["metric_type"], r["unit"]) for r in data}
            if combos != {(city, year, metric, "vehicles_per_day")}:
                mixed.append(f"{city} {year} {metric}: {combos}")
        check("Không trộn city/year/metric_type, unit luôn vehicles_per_day (6 truy vấn)", not mixed, "; ".join(mixed) or "6/6 đúng")

        # Duplicate keys only as flagged by the source
        dup_problems, dup_rows = [], 0
        for city, year in [("Montpellier", 2024), ("Madrid", 2025), ("Toulouse", 2022), ("Marseille", 2020)]:
            for metric in sorted(frame[(frame.city == city) & (frame.year == year)].metric_type.unique()):
                data = get("/traffic", city=city, year=year, metric_type=metric).json()["data"]
                seen: dict = {}
                for r in data:
                    seen.setdefault(tuple(r[k] for k in LOGICAL_KEY), []).append(r)
                for rows in seen.values():
                    if len(rows) > 1:
                        dup_rows += len(rows)
                        if not all("duplicate_key" in (r["quality_flags"] or "").split(";") for r in rows):
                            dup_problems.append(rows[0]["location_id"])
        ml = get("/traffic", city="Montpellier", ml_only="true").json()["data"]
        ml_dups = len(ml) - len({tuple(r[k] for k in LOGICAL_KEY) for r in ml})
        check("Khóa trùng chỉ xuất hiện khi nguồn gắn duplicate_key; ml_only không có khóa trùng",
              not dup_problems and ml_dups == 0,
              f"{dup_rows} dòng trùng khóa trong các trang trả về đều có duplicate_key; ml_only Montpellier: {ml_dups} khóa trùng")

        table = compare_records(client, frame)

    print("| Kiểm tra | Kết quả | Bằng chứng |\n|---|---|---|")
    for name, ok, evidence in results:
        print(f"| {name} | {'ĐẠT' if ok else 'KHÔNG ĐẠT'} | {evidence} |")
    print("\n" + "\n".join(table))
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    # The table is in Vietnamese; a redirected stdout on Windows defaults to cp1252 and cannot encode it.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
