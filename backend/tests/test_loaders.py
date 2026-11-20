"""Startup loading: required Team 1 files are validated, optional artifacts drive capabilities.

Every file here is FAKE data written to pytest's tmp_path, outside the repository.
"""
import json

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point

from backend import loaders
from backend.config import OPTIONAL_ARTIFACTS, Settings
from backend.loaders import RequiredDataError, file_fingerprint, load_store
from backend.main import create_app
from backend.tests.fake_data import (FAKE_CITY, default_rows, fake_metadata, fake_quality, fake_row, fake_traffic,
                                     write_fake_root)
from backend.tests.fixtures.build_fake_fixtures import (fake_graph_frame, fake_temporal_panel,
                                                        fake_temporal_station_trends, fake_temporal_summary)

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
                                  "graph": False, "predict": False, "quality": False, "network_aadt": False,
                                  "context": False, "bottleneck": False, "bottleneck_nodes": False,
                                  "placement": False, "placement_candidates": False}
    # stage 3 artifacts are not listed until their feature is integrated (config.INTEGRATED_EXTENSIONS)
    assert {m.name for m in store.missing_artifacts} == {a.name for a in OPTIONAL_ARTIFACTS}
    assert {m.reason for m in store.missing_artifacts} == {"not_found"}
    assert store.model_loaded is False
    assert len(store.data_fingerprint) == 12


def test_present_artifact_without_reader_is_not_integrated(fake_root, monkeypatch):
    schema = fake_root / "outputs" / "ml" / "model_schema.json"
    schema.parent.mkdir(parents=True)
    schema.write_text('{"fake": true}', encoding="utf-8")
    monkeypatch.delitem(loaders.OPTIONAL_READERS, "model_schema")  # every artifact has a reader now
    store = load_store(Settings(root=fake_root))
    reasons = {m.name: m.reason for m in store.missing_artifacts}
    assert reasons["model_schema"] == "not_integrated" and store.capabilities["predict"] is False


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


# ---------------------------------------------------------------- Team 3 temporal


def _install_temporal(root, panel_change=None, summary_change=None, trends_change=None, match_version=True):
    """Write the three FAKE Team 3 artifacts into root; `*_change` mutates before writing."""
    version = file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")
    panel, summary, trends = fake_temporal_panel(), fake_temporal_summary(), fake_temporal_station_trends()
    if match_version:
        panel["data_version"] = version
        summary["data_version"] = version
        for row in summary["by_city_year"]:
            row["data_version"] = version
    if panel_change is not None:
        panel = panel_change(panel)
    if summary_change is not None:
        summary = summary_change(summary)
    if trends_change is not None:
        trends = trends_change(trends)
    folder = root / "outputs" / "temporal"
    folder.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(folder / "temporal_panel.parquet", index=False)
    (folder / "temporal_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    trends.to_parquet(folder / "station_mann_kendall_theil_sen.parquet", index=False)
    return root


def _temporal_entry(root):
    store = load_store(Settings(root=root))
    missing = {m.name: m for m in store.missing_artifacts}
    return store, missing


def test_valid_temporal_artifacts_turn_the_capability_on(fake_root):
    store, missing = _temporal_entry(_install_temporal(fake_root))
    assert store.capabilities["temporal"] is True
    assert not {"temporal_panel", "temporal_summary", "temporal_station_trends"} & set(missing)
    panel = store.artifacts["temporal_panel"]
    assert sorted(panel) == ["FakeCityA"] and len(panel["FakeCityA"]) == 7
    summary = store.artifacts["temporal_summary"]
    assert summary["base_year"] == 2019 and sorted(summary["by_city"]) == ["FakeCityA"]
    assert summary["tests"][("FakeCityA", "AADT", "whole_road")]["p_value"] == 0.02
    trends = store.artifacts["temporal_station_trends"]
    assert trends["FakeCityA"][("AADT", "L1", "both")]["trend"] == "Increasing (FDR<0.05)"


def _panel_drop_column(frame):
    return frame.drop(columns="metric_type")


def _panel_duplicate_key(frame):
    frame.loc[1, "year"] = 2019
    return frame


def _panel_empty(frame):
    return frame.iloc[:0]


def _panel_unknown_vocab(frame):
    frame.loc[0, "flow_scope"] = "both"
    return frame


def _panel_mixed_versions(frame):
    frame.loc[1, "data_version"] = "deadbeef1234"
    return frame


def _panel_negative_value(frame):
    frame.loc[0, "value"] = -1.0
    return frame


def _panel_wrong_unit(frame):
    frame["unit"] = "vehicles_per_day"
    return frame


def _panel_null_city(frame):
    frame.loc[0, "city"] = None
    return frame


@pytest.mark.parametrize("change,expected", [
    (_panel_drop_column, "missing columns ['metric_type']"),
    (_panel_duplicate_key, "duplicated (city, year, location_id, direction, metric_type)"),
    (_panel_empty, "no rows"),
    (_panel_unknown_vocab, "unknown flow_scope"),
    (_panel_mixed_versions, "data_version must be one value"),
    (_panel_negative_value, "negative value"),
    (_panel_wrong_unit, "unit must be 'vehicles/day'"),
    (_panel_null_city, "city must be a non-empty string"),
])
def test_invalid_temporal_panel_switches_temporal_off(fake_root, change, expected):
    _, missing = _temporal_entry(_install_temporal(fake_root, panel_change=change))
    assert missing["temporal_panel"].reason == "invalid_schema"
    assert expected in missing["temporal_panel"].message


def test_temporal_panel_with_other_data_version_switches_off(fake_root):
    _, missing = _temporal_entry(_install_temporal(fake_root, match_version=False))
    assert missing["temporal_panel"].reason == "data_version_mismatch"
    assert "FAKEVERSION0" in missing["temporal_panel"].message


def _summary_drop_field(document):
    document["by_city_year"][0].pop("median")
    return document


def _summary_duplicate_key(document):
    document["by_city_year"][1]["year"] = document["by_city_year"][0]["year"]
    return document


def _summary_bad_scope(document):
    document["by_city_year"][0]["dominant_flow_scope"] = "both"
    return document


def _summary_bad_base_year(document):
    document["base_year"] = 1990
    return document


def _summary_bad_unit(document):
    document["unit"] = "vehicles_per_day"
    return document


@pytest.mark.parametrize("change,expected", [
    (_summary_drop_field, "missing fields ['median']"),
    (_summary_duplicate_key, "duplicated (city, metric_type, dominant_flow_scope, year)"),
    (_summary_bad_scope, "unknown dominant_flow_scope"),
    (_summary_bad_base_year, "base_year 1990 outside"),
    (_summary_bad_unit, "unit must be 'vehicles/day'"),
])
def test_invalid_temporal_summary_switches_temporal_off(fake_root, change, expected):
    _, missing = _temporal_entry(_install_temporal(fake_root, summary_change=change))
    assert missing["temporal_summary"].reason == "invalid_schema"
    assert expected in missing["temporal_summary"].message


def test_temporal_summary_with_other_data_version_switches_off(fake_root):
    def change(document):
        document["data_version"] = "OLDVERSION00"
        return document

    _, missing = _temporal_entry(_install_temporal(fake_root, summary_change=change))
    assert missing["temporal_summary"].reason == "data_version_mismatch"
    assert "OLDVERSION00" in missing["temporal_summary"].message


def _trends_drop_column(frame):
    return frame.drop(columns="p_adj_bh")


def _trends_duplicate_key(frame):
    frame.loc[1, "metric_type"] = "AADT"
    return frame


def _trends_null_city(frame):
    frame.loc[0, "city"] = None
    return frame


@pytest.mark.parametrize("change,expected", [
    (_trends_drop_column, "missing columns ['p_adj_bh']"),
    (_trends_duplicate_key, "duplicated (city, location_id, metric_type, direction)"),
    (_trends_null_city, "city must be a non-empty string"),
])
def test_invalid_temporal_station_trends_switches_temporal_off(fake_root, change, expected):
    _, missing = _temporal_entry(_install_temporal(fake_root, trends_change=change))
    assert missing["temporal_station_trends"].reason == "invalid_schema"
    assert expected in missing["temporal_station_trends"].message
