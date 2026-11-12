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
