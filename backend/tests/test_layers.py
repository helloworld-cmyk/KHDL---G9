"""/layers/clusters, /layers/lisa and /layers/graph on the FAKE Team 5 and Team 4 fixtures
(backend/tests/fixtures).

The fixtures are copied into a fake repository under pytest's tmp_path, never into outputs/.
"""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.config import TEAM5_DIR, Settings
from backend.loaders import file_fingerprint, load_store
from backend.main import create_app
from backend.schemas import ClusterProperties, GraphProperties, LisaProperties

API = "/api/v1"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SPATIAL_FIXTURE = FIXTURES / "FAKE_spatial_layers.geojson"
GRAPH_FIXTURE = FIXTURES / "FAKE_graph_features.parquet"
SETTINGS = dict(cors_origins=("http://localhost:8501",))
LISA_FIELDS = {"lisa_quadrant", "lisa_p_value", "lisa_q_value", "significance", "lisa_significant", "lisa_I"}
CLUSTER_FIELDS = {"cluster_id", "cluster_method", "cluster_probability", "imputed_any"}


def _source_features():
    return json.loads(SPATIAL_FIXTURE.read_text(encoding="utf-8"))["features"]


def _install(root, text=None):
    target = root / TEAM5_DIR / "spatial_layers.geojson"
    target.parent.mkdir(parents=True, exist_ok=True)
    if text is None:
        shutil.copyfile(SPATIAL_FIXTURE, target)
    else:
        target.write_text(text, encoding="utf-8")
    return root


def _install_graph(root, match_version=True):
    """Copy the Team 4 fixture into root; by default its data_version is the fake parquet's fingerprint."""
    frame = pd.read_parquet(GRAPH_FIXTURE)
    if match_version:
        frame["data_version"] = file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")
    target = root / "outputs" / "graph" / "graph_features.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(target)
    return root


@pytest.fixture
def layer_client(fake_root):
    with TestClient(create_app(Settings(root=_install(fake_root), **SETTINGS))) as client:
        yield client


@pytest.fixture
def graph_client(fake_root):
    with TestClient(create_app(Settings(root=_install(_install_graph(fake_root)), **SETTINGS))) as client:
        yield client


def test_spatial_capability_turns_on_with_a_valid_file(layer_client):
    health = layer_client.get(f"{API}/health").json()
    assert health["capabilities"]["spatial"] is True
    assert "spatial_layers" not in {m["name"] for m in health["missing_artifacts"]}
    assert health["status"] == "degraded"  # other teams' artifacts are still missing


def test_clusters_layer_has_cluster_fields_only(layer_client):
    response = layer_client.get(f"{API}/layers/clusters", params={"city": "FakeCityA", "year": 2025})
    assert response.status_code == 200
    body = response.json()
    assert body["layer_type"] == "clusters" and body["unit"] == "vehicles_per_day"
    assert body["data"]["type"] == "FeatureCollection"
    features = body["data"]["features"]
    assert [f["properties"]["location_id"] for f in features] == ["L1", "L2", "L3", "L4"]
    for feature in features:
        assert set(feature["properties"]) == set(ClusterProperties.model_fields)
        assert not set(feature["properties"]) & LISA_FIELDS
        assert feature["geometry"]["type"] == "Point"


def test_lisa_layer_has_lisa_fields_only(layer_client):
    features = layer_client.get(f"{API}/layers/lisa", params={"city": "FakeCityA", "year": 2025}).json()["data"]["features"]
    by_id = {f["properties"]["location_id"]: f["properties"] for f in features}
    assert by_id["L2"]["lisa_quadrant"] == "HH" and by_id["L2"]["significance"] is True
    assert by_id["L1"]["lisa_quadrant"] == "Not Significant" and by_id["L1"]["significance"] is False
    for properties in by_id.values():
        assert set(properties) == set(LisaProperties.model_fields)
        assert not set(properties) & CLUSTER_FIELDS


def test_layer_keeps_city_and_year(layer_client):
    features = layer_client.get(f"{API}/layers/clusters", params={"city": "FakeCityA", "year": 2024}).json()["data"]["features"]
    assert len(features) == 1
    properties = features[0]["properties"]
    assert (properties["city"], properties["year"], properties["location_id"]) == ("FakeCityA", 2024, "L1")
    assert properties["cluster_id"] == 1 and properties["value"] == 1100.0  # the 2024 row, not the 2025 one


def test_layer_rows_are_not_multiplied(layer_client):
    source = {}
    for feature in _source_features():
        p = feature["properties"]
        source.setdefault((p["city"], p["year"]), []).append(p["location_id"])
    for (city, year), ids in source.items():
        for layer_type in ("clusters", "lisa"):
            body = layer_client.get(f"{API}/layers/{layer_type}", params={"city": city, "year": year}).json()
            returned = [f["properties"]["location_id"] for f in body["data"]["features"]]
            assert body["total"] == len(ids) and sorted(returned) == sorted(ids)
            assert len(returned) == len(set(returned))


def test_geometry_and_values_match_the_file(layer_client):
    source = {(f["properties"]["year"], f["properties"]["location_id"]): f
              for f in _source_features() if f["properties"]["city"] == "FakeCityA"}
    body = layer_client.get(f"{API}/layers/clusters", params={"city": "FakeCityA", "year": 2025}).json()
    for feature in body["data"]["features"]:
        expected = source[(2025, feature["properties"]["location_id"])]
        assert feature["geometry"]["coordinates"] == expected["geometry"]["coordinates"]
        assert [feature["properties"]["lon"], feature["properties"]["lat"]] == expected["geometry"]["coordinates"]
        for field in ("value", "data_kind", "flow_scope", "quality_flags", "cluster_id", "imputed_any"):
            assert feature["properties"][field] == expected["properties"][field], field


def test_bbox_limit_and_truncation(layer_client):
    params = {"city": "FakeCityA", "year": 2025}
    inside = layer_client.get(f"{API}/layers/clusters", params={**params, "bbox": "9,49,11,51"}).json()
    assert "L4" not in {f["properties"]["location_id"] for f in inside["data"]["features"]}
    cut = layer_client.get(f"{API}/layers/clusters", params={**params, "limit": 2}).json()
    assert (cut["total"], cut["returned"], cut["truncated"]) == (4, 2, True)
    assert layer_client.get(f"{API}/layers/clusters", params={**params, "limit": 5001}).status_code == 413
    assert layer_client.get(f"{API}/layers/clusters", params={"city": "FakeCityA", "year": 2030}).status_code == 400


def test_city_or_year_without_layer_data(layer_client):
    missing = layer_client.get(f"{API}/layers/clusters", params={"city": "FakeCityB", "year": 2024})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    assert {"city": "FakeCityB", "year": 2025} in missing.json()["error"]["details"]["available"]
    unknown = layer_client.get(f"{API}/layers/clusters", params={"city": "Atlantis", "year": 2025})
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "city_not_found"


def test_graph_layer_is_still_unavailable(layer_client):
    response = layer_client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2025})
    assert response.status_code == 503
    assert [a["name"] for a in response.json()["error"]["details"]["artifacts"]] == ["graph_features"]


# ---------------------------------------------------------------- /layers/graph (Team 4)


def test_graph_capability_turns_on_with_a_valid_file(graph_client):
    health = graph_client.get(f"{API}/health").json()
    assert health["capabilities"]["graph"] is True
    assert "graph_features" not in {m["name"] for m in health["missing_artifacts"]}
    assert health["status"] == "degraded"  # other teams' artifacts are still missing


def test_graph_layer_properties_match_the_file(graph_client):
    response = graph_client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2025})
    assert response.status_code == 200
    body = response.json()
    assert body["layer_type"] == "graph" and body["unit"] == "vehicles_per_day"
    assert body["data"]["type"] == "FeatureCollection"
    features = body["data"]["features"]
    assert [f["properties"]["location_id"] for f in features] == ["L1", "L2", "L3", "L4", "L5"]
    assert (body["total"], body["returned"], body["truncated"]) == (5, 5, False)
    source = {row["location_id"]: row for _, row in pd.read_parquet(GRAPH_FIXTURE).iterrows()}
    for feature in features:
        properties = feature["properties"]
        assert set(properties) == set(GraphProperties.model_fields)
        assert not set(properties) & (LISA_FIELDS | CLUSTER_FIELDS)
        row = source[properties["location_id"]]
        assert feature["geometry"]["coordinates"] == [row["lon"], row["lat"]]
        for field in ("betweenness_length", "closeness_avg", "graph_match_status", "direction_mode"):
            expected = row[field]
            if isinstance(expected, float) and expected != expected:  # NaN -> null
                expected = None
            assert properties[field] == expected, field


def test_graph_layer_is_year_independent(graph_client):
    first = graph_client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2015}).json()
    second = graph_client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2025}).json()
    assert first["data"] == second["data"] and first["total"] == second["total"] == 5
    assert graph_client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2030}).status_code == 400


def test_graph_null_features_and_unmatched_row(graph_client):
    properties = {f["properties"]["location_id"]: f["properties"] for f in graph_client.get(
        f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2024}).json()["data"]["features"]}
    assert properties["L3"]["closeness_avg"] is None and properties["L3"]["betweenness_length"] == 0.014
    unmatched = properties["L5"]
    assert all(unmatched[name] is None for name in ("betweenness_length", "betweenness_time", "betweenness_local_2km",
                                                    "betweenness_local_5km", "degree_avg", "closeness_avg",
                                                    "intersection_density_300m"))
    assert unmatched["graph_match_status"] == "no_osmid" and unmatched["direction_mode"] == "no_match"
    assert unmatched["lon"] == 10.2 and unmatched["lat"] == 50.1


def test_graph_bbox_limit_and_truncation(graph_client):
    params = {"city": "FakeCityA", "year": 2025}
    inside = graph_client.get(f"{API}/layers/graph", params={**params, "bbox": "9,49,11,51"}).json()
    assert "L4" not in {f["properties"]["location_id"] for f in inside["data"]["features"]}
    cut = graph_client.get(f"{API}/layers/graph", params={**params, "limit": 2}).json()
    assert (cut["total"], cut["returned"], cut["truncated"]) == (5, 2, True)
    assert graph_client.get(f"{API}/layers/graph", params={**params, "limit": 5001}).status_code == 413


def test_graph_city_without_layer_data(graph_client):
    missing = graph_client.get(f"{API}/layers/graph", params={"city": "FakeCityB", "year": 2025})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    assert missing.json()["error"]["details"]["available"] == ["FakeCityA"]
    unknown = graph_client.get(f"{API}/layers/graph", params={"city": "Atlantis", "year": 2025})
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "city_not_found"


def test_repeated_graph_query_shares_one_cache_entry_across_years(fake_root):
    app = create_app(Settings(root=_install(_install_graph(fake_root)), **SETTINGS))
    with TestClient(app) as client:
        first = client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2024}).json()
        second = client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2025}).json()
        assert len(app.state.store.layer_cache) == 1
    assert first["data"] == second["data"]


def test_traffic_records_never_carry_cluster_or_lisa_fields(layer_client):
    data = layer_client.get(f"{API}/traffic", params={"city": "FakeCityA", "geometry_mode": "full"}).json()["data"]
    assert data and all(not set(record) & (LISA_FIELDS | CLUSTER_FIELDS) for record in data)


def test_repeated_layer_query_uses_the_cache(fake_root):
    app = create_app(Settings(root=_install(fake_root), **SETTINGS))
    with TestClient(app) as client:
        first = client.get(f"{API}/layers/lisa", params={"city": "FakeCityA", "year": 2025}).json()
        second = client.get(f"{API}/layers/lisa", params={"city": "FakeCityA", "year": 2025}).json()
        assert len(app.state.store.layer_cache) == 1
    assert first["data"] == second["data"]


def _broken(text_change):
    document = json.loads(SPATIAL_FIXTURE.read_text(encoding="utf-8"))
    text_change(document)
    return json.dumps(document)


def _set_crs(document):
    document["crs"]["properties"]["name"] = "urn:ogc:def:crs:EPSG::3035"


def _drop_cluster_id(document):
    del document["features"][0]["properties"]["cluster_id"]


def _duplicate_feature(document):
    document["features"].append(document["features"][0])


def _line_geometry(document):
    document["features"][0]["geometry"] = {"type": "LineString", "coordinates": [[10, 50], [10.1, 50.1]]}


def _unknown_quadrant(document):
    document["features"][0]["properties"]["lisa_quadrant"] = "High"


@pytest.mark.parametrize("text,expected", [
    (_broken(_set_crs), "CRS must be EPSG:4326"),
    (_broken(_drop_cluster_id), "missing properties ['cluster_id']"),
    (_broken(_duplicate_feature), "duplicated (city, year, location_id)"),
    (_broken(_line_geometry), "geometry must be a Point"),
    (_broken(_unknown_quadrant), "invalid ['lisa_quadrant']"),
    ("{not json", "not valid JSON"),
])
def test_invalid_layer_file_switches_capability_off(fake_root, text, expected):
    store = load_store(Settings(root=_install(fake_root, text)))
    entry = next(m for m in store.missing_artifacts if m.name == "spatial_layers")
    assert store.capabilities["spatial"] is False
    assert entry.reason == "invalid_schema" and expected in entry.message
    app = create_app(Settings(root=fake_root, **SETTINGS))
    with TestClient(app) as client:
        response = client.get(f"{API}/layers/clusters", params={"city": "FakeCityA", "year": 2025})
    assert response.status_code == 503
    assert response.json()["error"]["details"]["artifacts"][0]["reason"] == "invalid_schema"
