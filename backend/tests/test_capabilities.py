"""Capability states of optional artifacts: not_found, not_integrated, unreadable, invalid_schema, loaded.

Readers are replaced with monkeypatch; every file is FAKE and lives in pytest's tmp_path.
"""
import pytest
from fastapi.testclient import TestClient

from backend import loaders
from backend.config import Settings
from backend.loaders import load_store
from backend.main import create_app

API = "/api/v1"
SETTINGS = dict(cors_origins=("http://localhost:8501",))


def _touch(root, relative):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"fake": true}', encoding="utf-8")


def _reasons(store):
    return {m.name: m.reason for m in store.missing_artifacts}


def _reader_raising(error):
    def reader(path, context):
        raise error
    return reader


@pytest.mark.parametrize("error,reason", [(ValueError("bad columns"), "invalid_schema"),
                                          (OSError("disk error"), "unreadable")])
def test_reader_errors_switch_the_capability_off(fake_root, monkeypatch, error, reason):
    _touch(fake_root, "outputs/eda/eda_summary.json")
    monkeypatch.setitem(loaders.OPTIONAL_READERS, "eda_summary", _reader_raising(error))
    store = load_store(Settings(root=fake_root))
    assert _reasons(store)["eda_summary"] == reason and store.capabilities["eda"] is False


def test_loaded_artifact_switches_the_capability_on(fake_root, monkeypatch):
    _touch(fake_root, "outputs/eda/eda_summary.json")
    monkeypatch.setitem(loaders.OPTIONAL_READERS, "eda_summary", lambda path, context: {"parsed": True})
    store = load_store(Settings(root=fake_root))
    assert store.capabilities["eda"] is True and "eda_summary" not in _reasons(store)
    assert store.artifacts["eda_summary"] == {"parsed": True}


def test_capability_needs_every_artifact(fake_root, monkeypatch):
    """Team 3 delivers three files; one alone keeps the capability off and names the others."""
    _touch(fake_root, "outputs/temporal/temporal_summary.json")
    monkeypatch.setitem(loaders.OPTIONAL_READERS, "temporal_summary", lambda path, context: {})
    store = load_store(Settings(root=fake_root))
    assert store.capabilities["temporal"] is False
    reasons = _reasons(store)
    assert reasons["temporal_panel"] == "not_found" and reasons["temporal_station_trends"] == "not_found"
    assert "temporal_summary" not in reasons


def test_partial_team6_delivery_keeps_predict_503(fake_root):
    """model_schema.json without the pipeline: /predict stays 503 model_not_loaded with both reasons."""
    _touch(fake_root, "outputs/ml/model_schema.json")
    with TestClient(create_app(Settings(root=fake_root, **SETTINGS))) as client:
        health = client.get(f"{API}/health").json()
        response = client.post(f"{API}/predict", json={"city": "FakeCityA", "year": 2024, "osm_type": "primary",
                                                        "flow_scope": "whole_road", "lon": 10.0, "lat": 50.0})
    assert health["model_loaded"] is False and health["capabilities"]["predict"] is False
    assert response.status_code == 503 and response.json()["error"]["code"] == "model_not_loaded"
    reasons = {a["name"]: a["reason"] for a in response.json()["error"]["details"]["artifacts"]}
    assert reasons == {"model_pipeline": "not_found", "model_schema": "invalid_schema"}


def test_stats_503_reasons_follow_health(fake_root):
    _touch(fake_root, "outputs/eda/eda_summary.json")
    with TestClient(create_app(Settings(root=fake_root, **SETTINGS))) as client:
        missing = {m["name"]: m["reason"] for m in client.get(f"{API}/health").json()["missing_artifacts"]}
        eda = client.get(f"{API}/stats/eda", params={"city": "FakeCityA"}).json()["error"]
        temporal = client.get(f"{API}/stats/temporal", params={"city": "FakeCityA"}).json()["error"]
    assert [(a["name"], a["reason"]) for a in eda["details"]["artifacts"]] == [("eda_summary", missing["eda_summary"])]
    temporal_names = ("temporal_panel", "temporal_summary", "temporal_station_trends")
    assert {a["name"]: a["reason"] for a in temporal["details"]["artifacts"]} == {
        name: missing[name] for name in temporal_names}


def test_no_endpoint_returns_an_empty_success_when_artifacts_are_missing(fake_root):
    with TestClient(create_app(Settings(root=fake_root, **SETTINGS))) as client:
        responses = [
            client.get(f"{API}/stats/eda", params={"city": "FakeCityA"}),
            client.get(f"{API}/stats/temporal", params={"city": "FakeCityA"}),
            client.get(f"{API}/layers/clusters", params={"city": "FakeCityA", "year": 2025}),
            client.get(f"{API}/layers/lisa", params={"city": "FakeCityA", "year": 2025}),
            client.get(f"{API}/layers/graph", params={"city": "FakeCityA", "year": 2025}),
        ]
    assert all(r.status_code == 503 and "data" not in r.json() for r in responses)
