"""GET /stats/temporal: Team 3 mapping on the FAKE temporal artifacts (no real file is touched)."""
import json

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.loaders import file_fingerprint
from backend.main import create_app
from backend.tests.fake_data import FAKE_CITY, FAKE_CITY_B
from backend.tests.fixtures.build_fake_fixtures import (fake_temporal_panel, fake_temporal_station_trends,
                                                        fake_temporal_summary)

API = "/api/v1"
SETTINGS = dict(cors_origins=("http://localhost:8501",))


def _write_temporal(root):
    version = file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")
    panel, summary, trends = fake_temporal_panel(), fake_temporal_summary(), fake_temporal_station_trends()
    panel["data_version"] = version
    summary["data_version"] = version
    for row in summary["by_city_year"]:
        row["data_version"] = version
    folder = root / "outputs" / "temporal"
    folder.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(folder / "temporal_panel.parquet", index=False)
    (folder / "temporal_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    trends.to_parquet(folder / "station_mann_kendall_theil_sen.parquet", index=False)


@pytest.fixture
def temporal_root(fake_root):
    _write_temporal(fake_root)
    return fake_root


@pytest.fixture
def temporal_client(temporal_root):
    with TestClient(create_app(Settings(root=temporal_root, **SETTINGS))) as client:
        yield client


def _series(client, **params):
    response = client.get(f"{API}/stats/temporal", params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_city_level_series_come_from_the_summary(temporal_client):
    data = _series(temporal_client, city=FAKE_CITY)
    assert [s["metric_type"] for s in data] == ["AADT", "AAWT"] and all(s["location_id"] is None for s in data)
    aadt = data[0]
    assert [(p["year"], p["value"]) for p in aadt["points"]] == [(2019, 1000.0), (2020, 900.0), (2021, 1100.0)]
    assert [p["base_year_index"] for p in aadt["points"]] == [100.0, 90.0, 110.0]
    assert [p["n_locations"] for p in aadt["points"]] == [2, 2, 2]
    assert (aadt["trend"], aadt["theil_sen_slope"], aadt["mann_kendall_p_value"]) == ("increasing", 50.0, 0.02)
    aawt = data[1]
    assert aawt["trend"] is None and aawt["theil_sen_slope"] is None and aawt["mann_kendall_p_value"] is None


def test_station_series_come_from_the_panel(temporal_client):
    data = _series(temporal_client, city=FAKE_CITY, location_id="L1")
    assert [(s["metric_type"], s["direction"]) for s in data] == [("AADT", "both"), ("AAWT", "both")]
    aadt = data[0]
    assert [p["year"] for p in aadt["points"]] == [2019, 2020, 2021]
    assert [p["value"] for p in aadt["points"]] == [1000.0, 1100.0, 1200.0]
    assert [p["base_year_index"] for p in aadt["points"]] == [100.0, 110.0, 120.0]
    assert all(p["n_locations"] == 1 for p in aadt["points"])
    assert (aadt["trend"], aadt["theil_sen_slope"], aadt["mann_kendall_p_value"]) == ("increasing", 50.0, 0.02)
    assert aadt["quality_flags"] == "single_day_count_expanded"
    aawt = data[1]
    assert (aawt["trend"], aawt["theil_sen_slope"], aawt["mann_kendall_p_value"]) == ("stable", -20.0, 0.3)
    assert aawt["quality_flags"] is None


def test_excluded_panel_rows_are_still_served(temporal_client):
    data = _series(temporal_client, city=FAKE_CITY, location_id="L2")
    assert len(data) == 1 and data[0]["direction"] == "aller"
    assert [p["value"] for p in data[0]["points"]] == [500.0, 400.0]


def test_metric_filter_narrows_or_empties_the_result(temporal_client):
    assert [s["metric_type"] for s in _series(temporal_client, city=FAKE_CITY, metric_type="AADT")] == ["AADT"]
    assert _series(temporal_client, city=FAKE_CITY, metric_type="TR_AADT") == []
    invalid = temporal_client.get(f"{API}/stats/temporal", params={"city": FAKE_CITY, "metric_type": "nope"})
    assert invalid.status_code == 400 and invalid.json()["error"]["code"] == "invalid_filter"


def test_unknown_location_is_404(temporal_client):
    response = temporal_client.get(f"{API}/stats/temporal", params={"city": FAKE_CITY, "location_id": "nope"})
    assert response.status_code == 404 and response.json()["error"]["code"] == "location_not_found"


def test_city_without_temporal_data_is_404_with_available(temporal_client):
    response = temporal_client.get(f"{API}/stats/temporal", params={"city": FAKE_CITY_B})
    error = response.json()["error"]
    assert response.status_code == 404 and error["code"] == "not_found"
    assert error["details"]["available"] == [FAKE_CITY]