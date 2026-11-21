"""/stats/eda on the FAKE Team 2 fixture (backend/tests/fixtures/FAKE_eda_summary.json).

The fixture is copied into a fake repository under pytest's tmp_path, never into outputs/.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.loaders import file_fingerprint, load_store
from backend.main import create_app
from backend.schemas import EdaStat

API = "/api/v1"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "FAKE_eda_summary.json"
SETTINGS = dict(cors_origins=("http://localhost:8501",))


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _install(root, change=None, *, match_version=True):
    """Copy the fixture into root; by default its data_version is the fake parquet's fingerprint."""
    document = _fixture()
    if match_version:
        document["data_version"] = file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")
    if change:
        change(document)
    target = root / "outputs" / "eda" / "eda_summary.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document), encoding="utf-8")
    return root


@pytest.fixture
def eda_client(fake_root):
    with TestClient(create_app(Settings(root=_install(fake_root), **SETTINGS))) as client:
        yield client


def test_eda_capability_turns_on(eda_client):
    health = eda_client.get(f"{API}/health").json()
    assert health["capabilities"]["eda"] is True
    assert "eda_summary" not in {m["name"] for m in health["missing_artifacts"]}


def test_eda_rows_match_the_file_in_order(eda_client):
    body = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA"}).json()
    assert body["unit"] == "vehicles_per_day" and body["api_version"] == "v1"
    expected = [{k: (None if isinstance(v, float) and v != v else v) for k, v in row.items()}
                for row in _fixture()["by_city_road_type"]]  # NaN -> null
    assert body["data"] == expected
    assert set(body["data"][0]) == set(EdaStat.model_fields)  # the `tests` block is not served


def test_nan_becomes_null_and_null_osm_type_is_kept(eda_client):
    data = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA"}).json()["data"]
    residential = next(r for r in data if r["osm_type"] == "residential")
    assert residential["missing_maxspeed_rate"] is None and residential["missing_lanes_rate"] == 1.0
    aawt = next(r for r in data if r["metric_type"] == "AAWT")
    assert aawt["iqr"] is None
    assert any(r["osm_type"] is None for r in data)


def test_filters_by_metric_and_flow(eda_client):
    aadt = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA", "metric_type": "AADT"}).json()["data"]
    assert len(aadt) == 3 and {r["metric_type"] for r in aadt} == {"AADT"}
    # metric_type must exist in the loaded traffic data (the fake traffic has no AAWT)
    unknown = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA", "metric_type": "AAWT"})
    assert unknown.status_code == 400 and unknown.json()["error"]["code"] == "invalid_filter"
    one_way = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA", "flow_scope": "one_direction"}).json()
    assert {r["flow_scope"] for r in one_way["data"]} == {"one_direction"}
    none = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA", "metric_type": "TR_AADT"})
    assert none.status_code == 200 and none.json()["data"] == []  # valid filter, no row


def test_city_errors(eda_client):
    absent = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityB"})
    assert absent.status_code == 404 and absent.json()["error"]["code"] == "not_found"
    assert absent.json()["error"]["details"]["available"] == ["FakeCityA"]
    unknown = eda_client.get(f"{API}/stats/eda", params={"city": "Atlantis"})
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "city_not_found"
    bad = eda_client.get(f"{API}/stats/eda", params={"city": "FakeCityA", "flow_scope": "both"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_filter"


def test_other_data_version_switches_eda_off(fake_root):
    _install(fake_root, match_version=False)  # fixture keeps its placeholder FAKEVERSION0
    with TestClient(create_app(Settings(root=fake_root, **SETTINGS))) as client:
        health = client.get(f"{API}/health").json()
        response = client.get(f"{API}/stats/eda", params={"city": "FakeCityA"})
    entry = next(m for m in health["missing_artifacts"] if m["name"] == "eda_summary")
    assert health["capabilities"]["eda"] is False
    assert entry["reason"] == "data_version_mismatch" and "FAKEVERSION0" in entry["message"]
    assert response.status_code == 503
    assert response.json()["error"]["details"]["artifacts"][0]["reason"] == "data_version_mismatch"


def _drop_field(document):
    del document["by_city_road_type"][0]["median"]


def _duplicate_row(document):
    document["by_city_road_type"].append(document["by_city_road_type"][0])


def _bad_flow(document):
    document["by_city_road_type"][0]["flow_scope"] = "all_pooled"


def _negative_rate(document):
    document["by_city_road_type"][0]["missing_lanes_rate"] = -0.5


def _no_rows(document):
    document["by_city_road_type"] = []


@pytest.mark.parametrize("change,expected", [
    (_drop_field, "missing fields ['median']"),
    (_duplicate_row, "duplicated (city, metric_type, flow_scope, osm_type)"),
    (_bad_flow, "by_city_road_type[0]"),
    (_negative_rate, "by_city_road_type[0]"),
    (_no_rows, "by_city_road_type is empty"),
])
def test_invalid_eda_file_switches_eda_off(fake_root, change, expected):
    store = load_store(Settings(root=_install(fake_root, change)))
    entry = next(m for m in store.missing_artifacts if m.name == "eda_summary")
    assert store.capabilities["eda"] is False
    assert entry.reason == "invalid_schema" and expected in entry.message


def test_unreadable_json_is_invalid_schema(fake_root):
    target = fake_root / "outputs" / "eda" / "eda_summary.json"
    target.parent.mkdir(parents=True)
    target.write_text("{not json", encoding="utf-8")
    entry = next(m for m in load_store(Settings(root=fake_root)).missing_artifacts if m.name == "eda_summary")
    assert entry.reason == "invalid_schema" and "not valid JSON" in entry.message
