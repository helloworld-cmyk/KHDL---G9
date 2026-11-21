"""Write backend/mock_samples/ for Team 8.

cities.json, traffic.json (Team 1), stats_eda.json (Team 2) and stats_temporal.json (Team 3) are
built from the real files with the same startup loading and services as the API.
layers_clusters.geojson and prediction.json are ILLUSTRATIVE ONLY: no Team 5 or Team 6 output
exists yet, so their values are invented and each file says so in "_note".
"""
from __future__ import annotations

import json
from pathlib import Path

from backend.config import Settings
from backend.filters import build_traffic_filters
from backend.loaders import load_store
from backend.schemas import ClusterFeatureCollection, PredictResponse
from backend.services import envelope_fields
from backend.services.metadata import list_cities
from backend.services.statistics import get_eda, get_temporal
from backend.services.traffic import get_traffic

OUTPUT = Path(__file__).resolve().parents[1] / "mock_samples"

ILLUSTRATIVE_NOTE = ("MẪU MINH HỌA, CHƯA TỪ OUTPUT THẬT. Giá trị và location_id là bịa, chỉ để "
                     "dựng giao diện; không dùng để phân tích hay demo. Thay bằng output thật của {team} khi có.")


def _json(model) -> dict:
    """JSON-mode serialization, the same path as the HTTP responses (NaN/Inf -> null)."""
    return json.loads(model.model_dump_json())


def _write(name: str, payload: dict) -> None:
    path = OUTPUT / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote backend/mock_samples/{name}")


def _illustrative_clusters() -> dict:
    features = []
    for i, (lon, lat, cluster_id, value) in enumerate(
            [(-0.12, 51.50, 0, 12000.0), (-0.10, 51.52, 1, 45000.0), (-0.14, 51.49, 2, 3500.0)], start=1):
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "city": "London", "year": 2025, "location_id": f"MAU-{i:04d}", "metric_type": "AADT",
                "value": value, "data_kind": "observed", "flow_scope": "whole_road", "quality_flags": None,
                "cluster_id": cluster_id, "cluster_method": "kmeans", "imputed_any": False,
                "lon": lon, "lat": lat,
            },
        })
    collection = ClusterFeatureCollection.model_validate({"type": "FeatureCollection", "features": features})
    return {"_note": ILLUSTRATIVE_NOTE.format(team="Team 5 (outputs/2025/spatial_layers.geojson)"),
            **_json(collection)}


def _illustrative_prediction() -> dict:
    response = PredictResponse(**envelope_fields(), data={
        "predicted_aadt": 12345.0, "model_version": "MAU-MINH-HOA", "reference_interval": None,
        "out_of_domain": False, "warnings": ["Mẫu minh họa: chưa có model Team 6."],
        "disclaimer": "Dự báo thể hiện quan hệ thống kê, không phải quan hệ nhân quả.",
    })
    return {"_note": ILLUSTRATIVE_NOTE.format(team="Team 6 (outputs/ml/model_pipeline.joblib)"),
            **_json(response)}


def main() -> int:
    settings = Settings()
    store = load_store(settings)  # the server's startup loading and validation
    OUTPUT.mkdir(exist_ok=True)
    _write("cities.json", _json(list_cities(store)))
    filters = build_traffic_filters(city="London", year=2025, metric_type=None, flow_scope=None,
                                    ml_only=False, coverage_ok=False, bbox=None, geometry_mode="point",
                                    limit=20, known_metric_types=store.metric_types)
    _write("traffic.json", _json(get_traffic(store, filters)))
    _write("stats_eda.json", _json(get_eda(store, settings, "London", None, None)))
    if store.capabilities["temporal"]:
        _write("stats_temporal.json", _json(get_temporal(store, settings, "London", None, None)))
    else:
        print("temporal artifacts are not loaded: stats_temporal.json stays unchanged")
    _write("layers_clusters.geojson", _illustrative_clusters())
    _write("prediction.json", _illustrative_prediction())
    print(f"data_fingerprint {store.data_fingerprint}, rows {store.rows_loaded}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
