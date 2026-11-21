"""The real Team 1 files pass every startup check (read-only; skipped when the files are absent)."""
import pytest

from backend.config import REPO_ROOT, Settings
from backend.loaders import load_store

PARQUET = REPO_ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
SUMS = REPO_ROOT / "harmonized_traffic_data" / "SHA256SUMS"

pytestmark = pytest.mark.skipif(not PARQUET.is_file(), reason="traffic_clean.parquet not present")


@pytest.fixture(scope="module")
def real_store():
    return load_store(Settings())


def test_real_data_passes_startup_validation(real_store):
    assert len(real_store.traffic_by_city) == 35 and len(real_store.cities) == 35
    assert real_store.capabilities["traffic"] is True


def test_fingerprint_matches_sha256sums(real_store):
    sums = dict(line.split()[::-1] for line in SUMS.read_text(encoding="utf-8").splitlines() if line.strip())
    assert sums["traffic_clean.parquet"].startswith(real_store.data_fingerprint)


def test_real_frames_are_in_logical_order(real_store):
    for frame in real_store.traffic_by_city.values():
        assert frame["_order"].is_monotonic_increasing


def _without_timestamp(payload):
    return {k: v for k, v in payload.items() if k != "generated_at"}


def test_mock_samples_match_the_api(real_store):
    import json

    from fastapi.testclient import TestClient

    from backend.main import create_app

    samples = REPO_ROOT / "backend" / "mock_samples"
    app = create_app(Settings(cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = real_store
    with TestClient(app) as client:
        cities = client.get("/api/v1/cities").json()
        traffic = client.get("/api/v1/traffic", params={"city": "London", "year": 2025, "limit": 20}).json()
    hint = "run: python -m backend.scripts.build_mock_samples"
    assert _without_timestamp(cities) == _without_timestamp(
        json.loads((samples / "cities.json").read_text(encoding="utf-8"))), hint
    assert _without_timestamp(traffic) == _without_timestamp(
        json.loads((samples / "traffic.json").read_text(encoding="utf-8"))), hint


def test_every_eda_row_matches_the_team2_file(real_store):
    import json

    from fastapi.testclient import TestClient

    from backend.main import create_app

    document = json.loads((REPO_ROOT / "outputs" / "eda" / "eda_summary.json").read_text(encoding="utf-8"))
    assert real_store.capabilities["eda"] is True
    app = create_app(Settings(cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = real_store
    cities = sorted({row["city"] for row in document["by_city_road_type"]})
    served = []
    with TestClient(app) as client:
        for city in cities:
            response = client.get("/api/v1/stats/eda", params={"city": city})
            assert response.status_code == 200, city
            served += response.json()["data"]
    assert len(cities) == 30 and served == sorted(document["by_city_road_type"], key=lambda r: r["city"])


def test_eda_mock_sample_matches_the_api(real_store):
    import json

    from fastapi.testclient import TestClient

    from backend.main import create_app

    app = create_app(Settings(cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = real_store
    with TestClient(app) as client:
        eda = client.get("/api/v1/stats/eda", params={"city": "London"}).json()
    sample = json.loads((REPO_ROOT / "backend" / "mock_samples" / "stats_eda.json").read_text(encoding="utf-8"))
    assert _without_timestamp(eda) == _without_timestamp(sample), "run: python -m backend.scripts.build_mock_samples"


def test_temporal_city_series_matches_the_team3_summary(real_store):
    import json

    from fastapi.testclient import TestClient

    from backend.main import create_app

    document = json.loads((REPO_ROOT / "outputs" / "temporal" / "temporal_summary.json")
                          .read_text(encoding="utf-8"))
    assert real_store.capabilities["temporal"] is True
    city = "London"
    app = create_app(Settings(cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = real_store
    with TestClient(app) as client:
        response = client.get("/api/v1/stats/temporal", params={"city": city})
    assert response.status_code == 200
    served = response.json()["data"]
    expected = [row for row in document["by_city_year"] if row["city"] == city]
    assert sorted({(row["metric_type"]) for row in expected}) == sorted({s["metric_type"] for s in served})
    for series in served:
        rows = sorted((row for row in expected if row["metric_type"] == series["metric_type"]),
                      key=lambda row: row["year"])
        assert [point["year"] for point in series["points"]] == [row["year"] for row in rows]
        assert [point["value"] for point in series["points"]] == [row["median"] for row in rows]
        assert [point["base_year_index"] for point in series["points"]] == \
               [row["base_2019_index_median"] for row in rows]
        assert all(isinstance(row["n_locations"], int) for row in rows)


def test_temporal_mock_sample_matches_the_api(real_store):
    import json

    from fastapi.testclient import TestClient

    from backend.main import create_app

    app = create_app(Settings(cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = real_store
    with TestClient(app) as client:
        temporal = client.get("/api/v1/stats/temporal", params={"city": "London"}).json()
    sample = json.loads((REPO_ROOT / "backend" / "mock_samples" / "stats_temporal.json")
                        .read_text(encoding="utf-8"))
    assert _without_timestamp(temporal) == _without_timestamp(sample), \
        "run: python -m backend.scripts.build_mock_samples"


def test_temporal_station_series_matches_the_team3_panel(real_store):
    import pandas as pd
    from fastapi.testclient import TestClient

    from backend.main import create_app

    panel = pd.read_parquet(REPO_ROOT / "outputs" / "temporal" / "temporal_panel.parquet")
    trends = pd.read_parquet(REPO_ROOT / "outputs" / "temporal" / "station_mann_kendall_theil_sen.parquet")
    trend = trends[(trends["city"] == "London") & trends["theil_sen_slope_veh_yr"].notna()].iloc[0]
    expected = panel[(panel["city"] == trend["city"]) & (panel["location_id"] == trend["location_id"])
                     & (panel["metric_type"] == trend["metric_type"])
                     & (panel["direction"] == trend["direction"])].sort_values("year")
    app = create_app(Settings(cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = real_store
    with TestClient(app) as client:
        response = client.get("/api/v1/stats/temporal",
                              params={"city": trend["city"], "location_id": trend["location_id"]})
    assert response.status_code == 200
    series = next(s for s in response.json()["data"] if s["metric_type"] == trend["metric_type"]
                  and s["direction"] == trend["direction"])
    assert [point["year"] for point in series["points"]] == expected["year"].tolist()
    assert [point["value"] for point in series["points"]] == expected["value"].tolist()
    assert series["theil_sen_slope"] == trend["theil_sen_slope_veh_yr"]
    assert series["mann_kendall_p_value"] == trend["p_adj_bh"]
