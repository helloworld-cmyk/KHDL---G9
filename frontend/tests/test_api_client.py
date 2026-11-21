from components.prediction import _validate
from formatters import fmt
from api_client import ApiError
import api_client
import pytest
import os
import sys
os.environ["USE_MOCK"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

F = dict(city="London", year=2025, metric_type="AADT",
         flow_scope=None, ml_only=False)


def test_envelope_and_filter_consistency():
    rows, meta = api_client.traffic(F)
    assert meta["unit"] == "vehicles_per_day" and meta["api_version"] == "v1"
    assert rows and all(r["year"] == 2025 and r["city"] ==
                        "London" and r["metric_type"] == "AADT" for r in rows)


def test_flow_filter_applied():
    rows, _ = api_client.traffic({**F, "flow_scope": "whole_road"})
    assert {r["flow_scope"] for r in rows} == {"whole_road"}


def test_quality_flags_normalized_to_list():
    rows, _ = api_client.traffic({**F, "city": "Madrid"})
    assert all(isinstance(r["quality_flags"], list) for r in rows)


def test_missing_not_zero():
    rows, _ = api_client.traffic(F)
    assert any(r["osm_lanes"] is None for r in rows)
    assert fmt(None) == "Chưa rõ (Missing)" and fmt(
        float("nan")) == "Chưa rõ (Missing)"


@pytest.mark.parametrize("params,code", [({**F, "city": "Atlantis"}, "city_not_found"), ({**F, "year": 1999}, "invalid_filter")])
def test_structured_errors(params, code):
    with pytest.raises(ApiError) as e:
        api_client.traffic(params)
    assert e.value.code == code


def test_limit_cap_never_exceeds_hard_limit():
    rows, _ = api_client.traffic(F, limit=999999)
    assert len(rows) <= 5000


def test_layer_geojson_normalized_and_year_kept():
    recs = api_client.layer("lisa", F)
    assert recs and all(
        r["year"] == 2025 and "lon" in r and "lisa_quadrant" in r for r in recs)


def test_prediction_client_validation_blocks_bad_input():
    s = api_client.model_schema()["fields"]
    bad = dict(city="London", osm_type="primary",
               flow_scope="whole_road", osm_lanes=99, lon=0, lat=51)
    assert "osm_lanes" in _validate(s, bad)


def test_prediction_server_error_mapped():
    with pytest.raises(ApiError) as e:
        api_client.predict({"city": "London", "osm_type": "bogus",
                           "flow_scope": "whole_road", "lon": 0, "lat": 51})
    assert e.value.code == "invalid_prediction_input"


def test_mock_layers_cover_all_points_and_have_structure():
    import pandas as pd
    rows, _ = api_client.traffic(F)
    ids = {r["location_id"] for r in rows}
    for name, col in (("clusters", "cluster_id"), ("lisa", "lisa_quadrant"), ("graph", "betweenness")):
        recs = api_client.layer(name, F)
        # layer phủ đủ mọi điểm traffic
        assert {r["location_id"] for r in recs} == ids
        assert all(r[col] is not None for r in recs)
    assert len({r["cluster_id"] for r in api_client.layer("clusters", F)}) == 5
    lisa = pd.DataFrame(api_client.layer("lisa", F))
    assert (lisa["lisa_quadrant"] == "HH").sum() > 0 and (
        lisa["lisa_quadrant"] == "LL").sum() > 0


# ---------------- pipeline / độ mới dữ liệu (kế hoạch v3.1) ----------------
STEP_NAMES = ["fetch", "lake_push", "parse", "quality_gate",
              "build", "eda", "temporal", "graph", "spatial", "train", "reload"]


def test_fmt_vn_and_duration():
    from timeutil import fmt_vn, fmt_duration, seconds_between
    assert fmt_vn("2026-11-16T03:15:00Z") == "10:15 16/11/2026"
    # qua nửa đêm đổi cả ngày
    assert fmt_vn("2026-11-16T20:30:00Z") == "03:30 17/11/2026"
    assert fmt_vn(None) == "chưa có thông tin" and fmt_vn(
        "không phải ngày") == "không phải ngày"
    assert fmt_duration(402) == "6 phút 42 giây" and fmt_duration(
        41.2) == "41 giây" and fmt_duration(None) == "—"
    assert seconds_between("2026-11-16T03:15:00Z",
                           "2026-11-16T03:21:42Z") == 402


def test_runs_follow_contract_3b4(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "acceptance")
    runs = api_client.pipeline_runs(200)["runs"]
    for r in runs:                                                   # luôn đủ 11 bước theo thứ tự 3B.3
        assert [s["name"] for s in r["steps"]] == STEP_NAMES
        assert r["status"] in ("success", "failed", "no_new_data") and len(
            r["run_id"]) == 16 and r["run_id"].endswith("Z")
    assert {r["status"] for r in runs} == {"success", "failed", "no_new_data"}
    failed = next(r for r in runs if r["status"] == "failed")
    assert failed["failed_step"] == "quality_gate" and failed["error"] and failed["data"] is None and failed["model"] is None
    assert failed["quality"]["files_rejected"] == 1 and failed["quality"]["problems"][0]["problems"]
    nonew = next(r for r in runs if r["status"] == "no_new_data")
    assert nonew["steps"][0]["status"] == "success" and all(
        s["status"] == "not_run" for s in nonew["steps"][1:])
    assert nonew["failed_step"] is None and nonew["new_data"] == []


def test_pipeline_runs_total_returned_limit(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "acceptance")
    res = api_client.pipeline_runs(limit=2)
    assert len(res["runs"]) == 2 and res["total"] == 4
    # mới nhất trước
    assert res["runs"][0]["started_at"] > res["runs"][1]["started_at"]
    with pytest.raises(ApiError) as e:
        api_client.pipeline_runs(limit=0)
    assert e.value.code == "invalid_filter"


def test_health_matches_last_success_run(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "history")
    h, runs = api_client.health(), api_client.pipeline_runs(200)["runs"]
    last_ok = next(r for r in runs if r["status"] == "success")
    assert h["last_updated"] == last_ok["finished_at"] and h["new_data"] == last_ok["new_data"]
    assert h["pipeline_run_id"] == runs[0]["run_id"] and h["data_fingerprint"] == last_ok["data"]["fingerprint"]


def test_failed_run_keeps_last_success_time(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "failed")
    h, runs = api_client.health(), api_client.pipeline_runs(200)["runs"]
    assert h["pipeline_status"] == "failed" and runs[0]["status"] == "failed"
    # vẫn là mốc thành công trước đó
    assert h["last_updated"] and h["last_updated"] < runs[0]["started_at"]


def test_no_pipeline_run_yet(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "none")
    h, res = api_client.health(), api_client.pipeline_runs()
    assert h["last_updated"] is None and h["pipeline_status"] is None and h["new_data"] is None
    assert res["runs"] == [] and res["total"] == 0
    assert all(c["year_max"] == 2024 for c in api_client.cities()
               )          # dữ liệu ban đầu chỉ tới 2024


def test_year_max_grows_after_releases(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "history")
    ymax = {c["city"]: c["year_max"] for c in api_client.cities()}
    # đợt 1 và đợt 2
    assert ymax["Vienna"] == 2025 and ymax["London"] == 2025 and ymax["Madrid"] == 2025
    # thành phố không có số liệu 2025
    assert ymax["Amsterdam"] == 2024


def test_model_schema_has_plan_fields_and_year_required():
    s = api_client.model_schema()
    assert set(s["fields"]) == {"city", "year", "direction", "flow_scope", "osm_type", "osm_lanes", "osm_maxspeed",
                                "osm_oneway_implied", "lon", "lat"}
    assert s["fields"]["year"]["required"] and not s["fields"]["direction"]["required"] and s["target"] == "AADT"
    body = dict(city="London", osm_type="primary",
                flow_scope="whole_road", lon=0, lat=51)   # thiếu year
    assert "year" in _validate(s["fields"], body)
