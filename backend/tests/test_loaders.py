"""Startup loading: required Team 1 files are validated, optional artifacts drive capabilities.

Every file here is FAKE data written to pytest's tmp_path, outside the repository.
"""
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point

from backend.config import OPTIONAL_ARTIFACTS, Settings
from backend.loaders import RequiredDataError, file_fingerprint, load_store
from backend.main import create_app
from backend.tests.fake_data import (FAKE_CITY, default_rows, fake_metadata, fake_quality, fake_row, fake_traffic,
                                     write_fake_root)
from backend.tests.fixtures.build_fake_fixtures import fake_graph_frame

API = "/api/v1"
SETTINGS = dict(cors_origins=("http://localhost:8501",))


def _problems(root) -> str:
    with pytest.raises(RequiredDataError) as err:
        load_store(Settings(root=root))
    return "\n".join(err.value.problems)


def test_valid_fake_root_loads_with_optional_artifacts_missing(fake_root):
    store = load_store(Settings(root=fake_root))
    assert store.rows_loaded == 10 and set(store.traffic_by_city) == {"FakeCityA", "FakeCityB"}
    assert store.capabilities == {"traffic": True, "eda": False, "temporal": False, "spatial": False,
                                  "graph": False, "predict": False}
    assert {m.name for m in store.missing_artifacts} == {a.name for a in OPTIONAL_ARTIFACTS}
    assert {m.reason for m in store.missing_artifacts} == {"not_found"}
    assert store.model_loaded is False
    assert len(store.data_fingerprint) == 12


def test_present_artifact_without_reader_is_not_integrated(fake_root):
    summary = fake_root / "outputs" / "temporal" / "temporal_summary.json"  # Team 3: no reader yet
    summary.parent.mkdir(parents=True)
    summary.write_text('{"fake": true}', encoding="utf-8")
    store = load_store(Settings(root=fake_root))
    reasons = {m.name: m.reason for m in store.missing_artifacts}
    assert reasons["temporal_summary"] == "not_integrated" and store.capabilities["temporal"] is False


def test_missing_required_files_are_all_named(missing_root):
    problems = _problems(missing_root)
    for name in ("traffic_clean", "quality_by_city", "cities_metadata"):
        assert name in problems


def test_server_does_not_start_without_required_data(missing_root):
    app = create_app(Settings(root=missing_root, **SETTINGS))
    with pytest.raises(RequiredDataError):
        with TestClient(app):
            pass


def test_server_starts_degraded_and_serves_traffic(fake_root):
    app = create_app(Settings(root=fake_root, **SETTINGS))
    with TestClient(app) as client:
        health = client.get(f"{API}/health").json()
        traffic = client.get(f"{API}/traffic", params={"city": FAKE_CITY})
        layer = client.get(f"{API}/layers/clusters", params={"city": FAKE_CITY, "year": 2024})
    assert health["status"] == "degraded" and health["capabilities"]["traffic"] is True
    assert health["rows_loaded"] == 10 and health["cities_loaded"] == 2 and health["model_loaded"] is False
    assert {m["name"] for m in health["missing_artifacts"]} == {a.name for a in OPTIONAL_ARTIFACTS}
    assert traffic.status_code == 200 and traffic.json()["total"] == 9
    assert layer.status_code == 503 and layer.json()["error"]["code"] == "artifact_unavailable"


def _rows_with(**overrides):
    rows = default_rows()
    rows[0] = fake_row(**{"location_id": "L2", **overrides})
    return rows


@pytest.mark.parametrize("change,expected", [
    (lambda: fake_traffic(default_rows()).to_crs("EPSG:3857"), "CRS must be EPSG:4326"),
    (lambda: fake_traffic(_rows_with(year=2030)), "years outside 2015-2025"),
    (lambda: fake_traffic(_rows_with(data_kind="guessed")), "unknown data_kind"),
    (lambda: fake_traffic(_rows_with(flow_scope="both")), "unknown flow_scope"),
    (lambda: fake_traffic(_rows_with(location_id=None)), "null values in location_id"),
    (lambda: fake_traffic(_rows_with(value=-5.0)), "negative values"),
    (lambda: fake_traffic(_rows_with(months_covered=None)), "coverage_known does not match"),
    (lambda: fake_traffic(_rows_with(location_id="L1")), "without duplicate_key"),
    (lambda: fake_traffic(_rows_with(lon=500.0, geometry=Point(10, 50))), "lon/lat outside"),
    (lambda: fake_traffic(default_rows()).drop(columns="flow_scope"), "missing columns ['flow_scope']"),
])
def test_invalid_traffic_is_rejected(tmp_path, change, expected):
    root = tmp_path / "bad"
    write_fake_root(root, traffic=change())
    assert expected in _problems(root)


def test_unreadable_parquet_is_rejected(fake_root):
    (fake_root / "harmonized_traffic_data" / "traffic_clean.parquet").write_bytes(b"not a parquet file")
    assert "traffic_clean: unreadable" in _problems(fake_root)


def test_quality_must_match_traffic(tmp_path):
    quality = fake_quality()
    quality.loc[0, "metric_types"] = "AADT"
    quality.loc[1, "locations"] = 99
    write_fake_root(tmp_path / "q", quality=quality)
    problems = _problems(tmp_path / "q")
    assert "FakeCityA does not match traffic_clean (metric_types" in problems
    assert "FakeCityB does not match traffic_clean (locations 99 vs 1)" in problems


def test_quality_cities_must_match(tmp_path):
    write_fake_root(tmp_path / "q", quality=fake_quality().iloc[:1])
    assert "only in parquet: FakeCityB" in _problems(tmp_path / "q")


def test_metadata_must_cover_every_city(tmp_path):
    write_fake_root(tmp_path / "m", metadata=fake_metadata().iloc[:1])
    assert "cities_metadata: cities missing FakeCityB" in _problems(tmp_path / "m")


# ---------------------------------------------------------------- Team 4 graph_features


def _install_graph(root, change=None, match_version=True):
    """Write the FAKE Team 4 artifact into root; `change` mutates the frame before it is written."""
    frame = fake_graph_frame()
    if match_version:
        frame["data_version"] = file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")
    if change is not None:
        frame = change(frame)
    target = root / "outputs" / "graph" / "graph_features.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(target)
    return root


def _graph_entry(root):
    store = load_store(Settings(root=root))
    return store, next(m for m in store.missing_artifacts if m.name == "graph_features")


def test_valid_graph_artifact_turns_the_capability_on(fake_root):
    store = load_store(Settings(root=_install_graph(fake_root)))
    assert store.capabilities["graph"] is True
    assert "graph_features" not in {m.name for m in store.missing_artifacts}
    cities = store.artifacts["graph_features"]
    assert sorted(cities) == ["FakeCityA"] and len(cities["FakeCityA"]) == 5
    unmatched = next(r for r in cities["FakeCityA"] if r["location_id"] == "L5")
    assert unmatched["betweenness_length"] is None and unmatched["direction_mode"] == "no_match"
    assert (unmatched["lon"], unmatched["lat"]) == (10.2, 50.1)


def test_graph_artifact_with_other_data_version_switches_off(fake_root):
    _, entry = _graph_entry(_install_graph(fake_root, match_version=False))
    assert entry.reason == "data_version_mismatch" and "FAKEVERSION0" in entry.message


def _drop_column(frame):
    return frame.drop(columns="betweenness_time")


def _duplicate_key(frame):
    frame.loc[1, "location_id"] = "L1"
    return frame


def _empty(frame):
    return frame.iloc[:0]


def _unknown_status(frame):
    frame.loc[0, "graph_match_status"] = "connected"
    return frame


def _mixed_versions(frame):
    frame.loc[1, "data_version"] = "deadbeef1234"
    return frame


def _bad_lon(frame):
    frame.loc[0, "lon"] = 500.0
    return frame


def _null_city(frame):
    frame.loc[0, "city"] = None
    return frame


def _text_feature(frame):
    frame["betweenness_length"] = "high"  # a whole string column still writes a valid parquet
    return frame


@pytest.mark.parametrize("change,expected", [
    (_drop_column, "missing columns ['betweenness_time']"),
    (_duplicate_key, "duplicated (city, location_id)"),
    (_empty, "no rows"),
    (_unknown_status, "unknown graph_match_status"),
    (_mixed_versions, "data_version must be one value"),
    (_bad_lon, "lon 500.0 outside EPSG:4326 degrees"),
    (_null_city, "city must be a non-empty string"),
    (_text_feature, "betweenness_length must be a number"),
])
def test_invalid_graph_file_switches_graph_off(fake_root, change, expected):
    _, entry = _graph_entry(_install_graph(fake_root, change))
    assert entry.reason == "invalid_schema" and expected in entry.message


def test_unreadable_graph_parquet_is_invalid_schema(fake_root):
    _install_graph(fake_root)
    (fake_root / "outputs" / "graph" / "graph_features.parquet").write_bytes(b"not a parquet file")
    _, entry = _graph_entry(fake_root)
    assert entry.reason == "invalid_schema"
