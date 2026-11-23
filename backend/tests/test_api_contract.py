"""HTTP contract with an injected fake store: envelope, error format and 503 behaviour."""
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.tests.fake_data import FAKE_CITY

API = "/api/v1"


def _error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    return body["error"]


def test_traffic_envelope_and_truncation(client):
    response = client.get(f"{API}/traffic", params={"city": FAKE_CITY, "limit": 2})
    assert response.status_code == 200
    body = response.json()
    assert {"api_version", "data_version", "generated_at", "unit", "data", "total", "returned", "truncated"} <= set(body)
    assert body["returned"] == 2 and body["total"] == 9 and body["truncated"] is True
    assert all("total" not in record for record in body["data"])


def test_traffic_json_keeps_null_through_fastapi(client):
    body = client.get(f"{API}/traffic", params={"city": FAKE_CITY, "geometry_mode": "full"}).json()
    l3 = next(r for r in body["data"] if r["location_id"] == "L3")
    assert l3["value"] is None and l3["osm_lanes"] is None and l3["months_covered"] is None
    zero = next(r for r in body["data"] if r["location_id"] == "L1" and r["metric_type"] == "TR_AADT")
    assert zero["value"] == 0.0
    line = next(r for r in body["data"] if r["location_id"] == "LINE")
    assert line["geometry"]["type"] == "LineString" and line["s85"] is None


def test_traffic_never_mixes_city_year_or_metric(client):
    body = client.get(f"{API}/traffic", params={"city": FAKE_CITY, "year": 2024, "metric_type": "AADT"}).json()
    assert {(r["city"], r["year"], r["metric_type"]) for r in body["data"]} == {(FAKE_CITY, 2024, "AADT")}


@pytest.mark.parametrize("params,status,code", [
    ({}, 400, "invalid_filter"),
    ({"city": FAKE_CITY, "year": 1999}, 400, "invalid_filter"),
    ({"city": FAKE_CITY, "year": "abc"}, 400, "invalid_filter"),
    ({"city": FAKE_CITY, "bbox": "1,2,3"}, 400, "invalid_filter"),
    ({"city": FAKE_CITY, "flow_scope": "both"}, 400, "invalid_filter"),
    ({"city": FAKE_CITY, "metric_type": "AADTX"}, 400, "invalid_filter"),
    ({"city": FAKE_CITY, "limit": 5001}, 413, "limit_too_large"),
    ({"city": "Atlantis"}, 404, "city_not_found"),
])
def test_traffic_errors(client, params, status, code):
    error = _error(client.get(f"{API}/traffic", params=params), status, code)
    assert "input" not in str(error["details"])


def test_unknown_route_and_layer_type(client):
    _error(client.get(f"{API}/nope"), 404, "not_found")
    _error(client.get(f"{API}/layers/heatmap", params={"city": FAKE_CITY, "year": 2024}), 404, "not_found")


@pytest.mark.parametrize("layer,capability,artifact", [("clusters", "spatial", "spatial_layers"),
                                                        ("lisa", "spatial", "spatial_layers"),
                                                        ("graph", "graph", "graph_features")])
def test_layers_unavailable_are_503_with_artifact_name(client, layer, capability, artifact):
    error = _error(client.get(f"{API}/layers/{layer}", params={"city": FAKE_CITY, "year": 2024}),
                   503, "artifact_unavailable")
    assert error["details"]["capability"] == capability
    assert artifact in [a["name"] for a in error["details"]["artifacts"]]


def test_stats_are_503_with_the_reason_of_health(client):
    eda = _error(client.get(f"{API}/stats/eda", params={"city": FAKE_CITY}), 503, "artifact_unavailable")
    assert [(a["name"], a["reason"]) for a in eda["details"]["artifacts"]] == [("eda_summary", "not_found")]
    health = client.get(f"{API}/health").json()
    assert {"name": "eda_summary", "reason": "not_found"}.items() <= next(
        m for m in health["missing_artifacts"] if m["name"] == "eda_summary").items()
    temporal = _error(client.get(f"{API}/stats/temporal", params={"city": FAKE_CITY}), 503, "artifact_unavailable")
    assert {a["name"] for a in temporal["details"]["artifacts"]} == {
        "temporal_panel", "temporal_summary", "temporal_station_trends"}
    _error(client.get(f"{API}/stats/eda", params={"city": "Atlantis"}), 404, "city_not_found")


def test_predict_without_model_is_503_and_bad_body_is_422(client):
    body = {"city": "London", "year": 2024, "osm_type": "primary", "flow_scope": "whole_road",
            "lon": -0.12, "lat": 51.5}
    _error(client.post(f"{API}/predict", json=body), 503, "model_not_loaded")
    _error(client.post(f"{API}/predict", json={"city": "London"}), 422, "invalid_prediction_input")
    _error(client.post(f"{API}/predict", json={**body, "cluster_id": 3}), 422, "invalid_prediction_input")


def test_no_store_means_503_not_empty_success(missing_root):
    app = create_app(Settings(root=missing_root, cors_origins=("http://localhost:8501",)), load_data=False)
    with TestClient(app) as test_client:
        error = _error(test_client.get(f"{API}/cities"), 503, "artifact_unavailable")
    assert {a["name"] for a in error["details"]["artifacts"]} == {"traffic_clean", "quality_by_city", "cities_metadata"}


def test_unexpected_error_is_500_internal_error(fake_store, missing_root):
    app = create_app(Settings(root=missing_root, cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = fake_store

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret detail")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        error = _error(test_client.get("/boom"), 500, "internal_error")
    assert "secret" not in error["message"]


def test_wildcard_cors_is_rejected(missing_root):
    with pytest.raises(ValueError):
        create_app(Settings(root=missing_root, cors_origins=("*",)))


def test_cities_and_health(client):
    cities = client.get(f"{API}/cities").json()
    assert [c["city"] for c in cities["data"]] == ["FakeCityA", "FakeCityB"]
    health = client.get(f"{API}/health").json()
    assert health["rows_loaded"] == 10 and health["cities_loaded"] == 2 and health["model_loaded"] is False


def test_openapi_file_is_current(missing_root):
    import json
    from pathlib import Path

    exported = json.loads((Path(__file__).resolve().parents[1] / "openapi.json").read_text(encoding="utf-8"))
    current = create_app(Settings(root=missing_root, cors_origins=("http://localhost:8501",)), load_data=False).openapi()
    assert exported == current, "run: python -m backend.scripts.export_openapi"
