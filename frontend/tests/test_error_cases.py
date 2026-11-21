"""Kiểm thử các trường hợp lỗi: tầng API client (giả lập HTTP) và tầng giao diện (AppTest).

Chạy:  cd frontend && pytest tests/test_error_cases.py -v
Không cần backend: dùng mock và giả lập phản hồi lỗi.
"""
from api_client import ApiError
import config
import api_client
from streamlit.testing.v1 import AppTest
import streamlit as st
import requests
import pytest
import json
import os
import sys

os.environ["USE_MOCK"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    # app.py đọc assets/style.css theo đường dẫn tương đối
    monkeypatch.chdir(ROOT)
    monkeypatch.delenv("MOCK_PIPELINE", raising=False)
    # cache của lần chạy trước không được ảnh hưởng lần sau
    st.cache_data.clear()
    yield
    st.cache_data.clear()


# ============================ Tầng API client (giả lập HTTP thật) ============================
class FakeResp:
    def __init__(self, status, body=None, text=None):
        self.status_code, self._body = status, body
        self.text = text if text is not None else (
            json.dumps(body) if body is not None else "")
        self.ok = status < 400

    def json(self):
        if self._body is None:
            raise ValueError("không phải JSON")
        return self._body


def real_mode(monkeypatch, response=None, raises=None):
    """Tắt mock và thay requests.request bằng phản hồi giả."""
    monkeypatch.setattr(config, "USE_MOCK", False)

    def fake(*args, **kwargs):
        if raises:
            raise raises
        return response
    monkeypatch.setattr(api_client.requests, "request", fake)


def err_body(code, message="lỗi giả lập"):
    return {"error": {"code": code, "message": message, "details": {}}}


@pytest.mark.parametrize("status,code", [
    (400, "invalid_filter"), (404, "city_not_found"), (404,
                                                       "location_not_found"), (413, "limit_too_large"),
    (422, "invalid_prediction_input"), (503, "artifact_unavailable"), (503,
                                                                       "model_not_loaded"), (500, "internal_error"),
])
def test_structured_http_errors_keep_code_and_status(monkeypatch, status, code):
    real_mode(monkeypatch, FakeResp(status, err_body(code)))
    with pytest.raises(ApiError) as e:
        api_client.health()
    assert e.value.code == code and e.value.status == status and "lỗi giả lập" in str(
        e.value)


@pytest.mark.parametrize("exc", [requests.ConnectionError("refused"), requests.Timeout("timeout")])
def test_connection_and_timeout_become_connection_error(monkeypatch, exc):
    real_mode(monkeypatch, raises=exc)
    with pytest.raises(ApiError) as e:
        api_client.cities()
    assert e.value.code == "connection" and e.value.status is None


# ví dụ trang HTML 502 của proxy
def test_non_json_error_body_falls_back_to_http_code(monkeypatch):
    real_mode(monkeypatch, FakeResp(
        502, None, text="<html>Bad Gateway</html>"))
    with pytest.raises(ApiError) as e:
        api_client.traffic(dict(city="London", year=2025,
                           metric_type="AADT", flow_scope=None, ml_only=False))
    assert e.value.code == "http_502"


# FastAPI mặc định trả {"detail": ...}
def test_error_json_without_error_key(monkeypatch):
    real_mode(monkeypatch, FakeResp(500, {"detail": "boom"}))
    with pytest.raises(ApiError) as e:
        api_client.cities()
    assert e.value.code == "http_500"


def test_success_but_not_json(monkeypatch):
    real_mode(monkeypatch, FakeResp(200, None, text="OK"))
    with pytest.raises(ApiError) as e:
        api_client.health()
    assert e.value.code == "internal_error"


@pytest.mark.parametrize("call", [api_client.cities, lambda: api_client.pipeline_runs(5), lambda: api_client.predict({})])
# thiếu khóa "data" -> không được âm thầm coi là rỗng
def test_success_but_missing_data_envelope(monkeypatch, call):
    real_mode(monkeypatch, FakeResp(200, {"api_version": "v1"}))
    with pytest.raises(ApiError) as e:
        call()
    assert e.value.code == "internal_error"


def test_missing_model_schema_file(monkeypatch):
    monkeypatch.setattr(config, "USE_MOCK", False)
    monkeypatch.setattr(config, "MODEL_SCHEMA_PATH",
                        "/khong/ton/tai/model_schema.json")
    with pytest.raises(ApiError) as e:
        api_client.model_schema()
    assert e.value.code == "artifact_unavailable"


def test_corrupt_model_schema_file(monkeypatch, tmp_path):
    bad = tmp_path / "model_schema.json"
    bad.write_text("{ không phải json", encoding="utf-8")
    monkeypatch.setattr(config, "USE_MOCK", False)
    monkeypatch.setattr(config, "MODEL_SCHEMA_PATH", str(bad))
    with pytest.raises(ApiError) as e:
        api_client.model_schema()
    assert e.value.code == "artifact_unavailable"


def test_limit_is_capped_before_sending(monkeypatch):
    sent = {}
    monkeypatch.setattr(config, "USE_MOCK", False)

    def fake(method, url, params=None, json=None, timeout=None):
        sent.update(params or {})
        return FakeResp(200, {"data": []})
    monkeypatch.setattr(api_client.requests, "request", fake)
    api_client.traffic(dict(city="London", year=2025, metric_type="AADT",
                       flow_scope=None, ml_only=False), limit=999999)
    assert int(sent["limit"]) == config.HARD_LIMIT


def test_bad_timestamps_do_not_crash():
    from timeutil import fmt_vn
    for bad in ("", None, "2026-13-45T99:00:00Z", "hôm qua", 12345):
        # không được raise
        fmt_vn(bad)
    # sai định dạng: giữ nguyên chuỗi để người dùng thấy
    assert fmt_vn("2026-13-45T99:00:00Z") == "2026-13-45T99:00:00Z"


# ============================ Tầng giao diện (AppTest) ============================
def open_app():
    return AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=120).run()


def msgs(at, kind):
    return [e.value for e in getattr(at, kind)] + [e.value for e in getattr(at.sidebar, kind)]


def has(at, kind, text):
    return any(text in m for m in msgs(at, kind))


def checkbox(at, prefix):
    return [c for c in at.sidebar.checkbox if c.label.startswith(prefix)][0]


def raise_api(code, message="lỗi giả lập", status=None):
    def _raise(*a, **k):
        raise ApiError(code, message, status)
    return _raise


def test_ui_backend_down_shows_error_and_stops(monkeypatch):
    monkeypatch.setattr(api_client, "health",
                        raise_api("connection", "refused"))
    at = open_app()
    assert not at.exception and has(at, "error", "Backend không phản hồi")
    # không vẽ bản đồ khi chưa có API
    assert len(at.tabs) == 0 or not at.get("deck_gl_json_chart")


def test_ui_cities_error_stops_app(monkeypatch):
    monkeypatch.setattr(api_client, "cities",
                        raise_api("internal_error", "500"))
    at = open_app()
    assert not at.exception and has(at, "error", "Lỗi nội bộ backend")


def test_ui_limit_too_large(monkeypatch):
    monkeypatch.setattr(api_client, "traffic", raise_api(
        "limit_too_large", "limit>5000", 413))
    at = open_app()
    assert not at.exception and has(at, "error", "tối đa 5000")


def test_ui_invalid_filter_from_traffic(monkeypatch):
    monkeypatch.setattr(api_client, "traffic", raise_api(
        "invalid_filter", "metric_type không hợp lệ", 400))
    at = open_app()
    assert not at.exception and has(at, "error", "Bộ lọc không hợp lệ")


def test_ui_empty_traffic_shows_info(monkeypatch):
    monkeypatch.setattr(api_client, "traffic", lambda *a, **
                        k: ([], {"unit": config.EXPECTED_UNIT}))
    at = open_app()
    assert not at.exception and has(
        at, "info", "Không có dữ liệu với bộ lọc này")


def test_ui_response_not_matching_filter_is_blocked(monkeypatch):
    real = api_client.traffic

    def wrong_year(*a, **k):
        rows, meta = real(*a, **k)
        for r in rows:
            # API trả nhầm năm
            r["year"] += 1
        return rows, meta
    monkeypatch.setattr(api_client, "traffic", wrong_year)
    at = open_app()
    assert not at.exception and has(at, "error", "không khớp filter")
    # không vẽ dữ liệu sai năm
    assert not at.get("deck_gl_json_chart")


def test_ui_unit_mismatch_warns(monkeypatch):
    real = api_client.traffic
    monkeypatch.setattr(api_client, "traffic", lambda *a, **k: (
        lambda r: (r[0], {**r[1], "unit": "vehicles_per_hour"}))(real(*a, **k)))
    at = open_app()
    assert not at.exception and has(at, "warning", "Đơn vị response")


@pytest.mark.parametrize("name,label", [("eda", "EDA"), ("temporal", "Temporal")])
def test_ui_503_on_stats_does_not_break_dashboard(monkeypatch, name, label):
    monkeypatch.setattr(api_client, name, raise_api(
        "artifact_unavailable", "chưa bàn giao", 503))
    at = open_app()
    assert not at.exception and has(at, "info", f"{label} chưa khả dụng")
    # các tab khác vẫn chạy
    assert at.get("deck_gl_json_chart")


@pytest.mark.parametrize("prefix,code", [("Cluster", "artifact_unavailable"), ("LISA", "internal_error"), ("Graph", "artifact_unavailable")])
def test_ui_layer_error_keeps_traffic_points(monkeypatch, prefix, code):
    monkeypatch.setattr(api_client, "layer", raise_api(code, "layer lỗi", 503))
    at = open_app()
    checkbox(at, prefix).check().run()
    assert not at.exception and has(at, "warning", "không khả dụng")
    # vẫn còn điểm traffic
    assert at.get("deck_gl_json_chart")


def test_ui_layer_wrong_city_year_is_rejected(monkeypatch):
    monkeypatch.setattr(api_client, "layer", lambda name, f, limit=5000: [
        {"location_id": "X", "city": "Paris", "year": 1999, "cluster_id": 1}])
    at = open_app()
    checkbox(at, "Cluster").check().run()
    assert not at.exception and has(at, "error", "lệch city/year")


def test_ui_layer_capability_disabled(monkeypatch):
    real = api_client.health
    monkeypatch.setattr(api_client, "health", lambda: {
                        **real(), "capabilities": {**real()["capabilities"], "spatial": False}})
    at = open_app()
    assert checkbox(at, "Cluster").disabled and checkbox(
        at, "LISA").disabled and not checkbox(at, "Graph").disabled


def test_ui_degraded_health_warns(monkeypatch):
    real = api_client.health
    monkeypatch.setattr(api_client, "health", lambda: {
                        **real(), "status": "degraded", "missing_artifacts": ["model_pipeline"]})
    at = open_app()
    assert not at.exception and has(at, "warning", "degraded") and has(
        at, "warning", "model_pipeline")


def test_ui_predict_capability_off_disables_button(monkeypatch):
    real = api_client.health
    monkeypatch.setattr(api_client, "health", lambda: {
                        **real(), "capabilities": {**real()["capabilities"], "predict": False}})
    at = open_app()
    assert has(at, "error", "Model chưa sẵn sàng")
    assert [b for b in at.button if b.label == "Dự báo AADT"][0].disabled


def test_ui_model_schema_missing_falls_back(monkeypatch):
    monkeypatch.setattr(api_client, "model_schema", raise_api(
        "artifact_unavailable", "không có file"))
    at = open_app()
    assert not at.exception and has(at, "warning", "model_schema.json")
    # form vẫn dựng được từ schema tối thiểu
    assert [b for b in at.button if b.label == "Dự báo AADT"]


def test_ui_predict_server_error_is_shown(monkeypatch):
    monkeypatch.setattr(api_client, "predict", raise_api(
        "invalid_prediction_input", "osm_type sai", 422))
    at = open_app()
    [b for b in at.button if b.label == "Dự báo AADT"][0].click().run()
    assert not at.exception and has(at, "error", "invalid_prediction_input")


def test_ui_predict_out_of_range_is_blocked_client_side(monkeypatch):
    called = []
    monkeypatch.setattr(api_client, "predict",
                        lambda body: called.append(body))
    at = open_app()
    [n for n in at.number_input if n.label.startswith(
        "year")][0].set_value(1999).run()
    [b for b in at.button if b.label == "Dự báo AADT"][0].click().run()
    # không gọi API khi input sai
    assert has(at, "error", "Ngoài khoảng") and not called


def test_ui_model_data_version_mismatch_warns(monkeypatch):
    real = api_client.model_schema
    monkeypatch.setattr(api_client, "model_schema", lambda: {
                        **real(), "data_version": "ffffffffffff"})
    at = open_app()
    assert has(at, "warning", "khác bản đang hiển thị")


def test_ui_pipeline_history_error_does_not_break_other_tabs(monkeypatch):
    monkeypatch.setattr(api_client, "pipeline_runs",
                        raise_api("connection", "refused"))
    at = open_app()
    assert not at.exception and has(
        at, "error", "Không tải được lịch sử pipeline")
    assert at.get("deck_gl_json_chart")


def test_ui_pipeline_never_ran(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "none")
    at = open_app()
    assert not at.exception and has(
        at, "info", "Chưa có lần chạy pipeline nào")
    assert any("chưa có thông tin" in c.lower() for c in msgs(at, "caption"))
    assert not has(at, "warning", "bị lỗi")


def test_ui_pipeline_failed_run_warns_and_dashboard_still_works(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "failed")
    at = open_app()
    assert not at.exception and has(
        at, "warning", "bị lỗi")              # cảnh báo đầu trang
    # tab pipeline nêu đúng bước lỗi
    assert has(at, "error", "quality_gate")
    # dashboard vẫn có dữ liệu lần trước
    assert at.get("deck_gl_json_chart")


def test_ui_pipeline_no_new_data_is_not_an_error(monkeypatch):
    monkeypatch.setenv("MOCK_PIPELINE", "no_new_data")
    at = open_app()
    assert not at.exception and has(
        at, "info", "không có gì mới") and not has(at, "warning", "bị lỗi")


def test_ui_garbage_timestamp_in_health_does_not_crash(monkeypatch):
    real = api_client.health
    monkeypatch.setattr(api_client, "health", lambda: {
                        **real(), "last_updated": "không phải ngày"})
    at = open_app()
    assert not at.exception and any(
        "không phải ngày" in c for c in msgs(at, "caption"))
