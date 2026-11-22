"""Write backend/mock_samples/ for Team 8.

cities.json, traffic.json (Team 1), stats_eda.json (Team 2) and stats_temporal.json (Team 3) are
built from the real files with the same startup loading and services as the API.
layers_clusters.geojson, prediction.json and pipeline_runs.json are ILLUSTRATIVE ONLY: there is no
Team 5 layer for every city, no model in outputs/ml/ and no pipeline run yet, so their values are
invented and each file says so in "_note".
"""
from __future__ import annotations

import json
from pathlib import Path

from backend.config import PIPELINE_STEPS, Settings
from backend.filters import build_traffic_filters
from backend.loaders import load_store
from backend.schemas import ClusterFeatureCollection, PipelineRunsResponse, PredictResponse
from backend.services import envelope_fields
from backend.services.metadata import list_cities
from backend.services.prediction import DISCLAIMER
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
        "out_of_domain": False,
        "warnings": ["missing: osm_maxspeed not given, the model imputes its training median"],
        "disclaimer": DISCLAIMER,
    })
    return {"_note": ILLUSTRATIVE_NOTE.format(team="Team 6 (outputs/ml/model_pipeline.joblib)"),
            **_json(response)}


def _failed_run() -> dict:
    """Round 2 stopped by the quality gate: the failed run of contracts/pipeline_history.jsonl (plan 3B.4)."""
    error = "London_AADT_2025.geojson: negative AADT in 3 rows"
    steps = [{"name": name, "status": "not_run", "seconds": 0.0, "message": None} for name in PIPELINE_STEPS]
    for name, status, seconds, message in (("fetch", "success", 52.0, None),
                                           ("lake_push", "skipped", 0.0, "S3_BUCKET not set"),
                                           ("parse", "success", 7.4, None), ("quality_gate", "failed", 2.2, error)):
        steps[PIPELINE_STEPS.index(name)].update(status=status, seconds=seconds, message=message)
    return {"run_id": "20261117T020000Z", "started_at": "2026-11-17T02:00:00Z",
            "finished_at": "2026-11-17T02:01:15Z", "status": "failed", "release": 2, "release_id": None,
            "failed_step": "quality_gate", "error": error, "steps": steps,
            "new_data": [{"city": "London", "year": 2025, "layer1_rows": 410},
                         {"city": "Madrid", "year": 2025, "layer1_rows": 380}],
            "quality": {"files_checked": 2, "files_rejected": 1, "problems": [
                {"file": "datasets/United Kingdom/London/treated/London_AADT_2025.geojson",
                 "problems": ["negative AADT in 3 rows"]}]},
            "data": None, "model": None}


def _illustrative_pipeline_runs() -> dict:
    """GET /pipeline/runs?limit=20 after a successful round 1, a run that found nothing new and a failed run."""
    def run(run_id, started, finished, status, new_data):
        steps = [{"name": name, "status": "success" if status == "success" or name == "fetch" else "not_run",
                  "seconds": 12.5 if status == "success" or name == "fetch" else 0.0, "message": None}
                 for name in PIPELINE_STEPS]
        if status == "success":
            # 2A run (plan part 9, item 3): analysis steps skipped with a reason, reload prints the restart
            # command and returns 10
            for name, message in (("lake_push", "S3_BUCKET not set"), ("eda", "assets.eda not available yet"),
                                  ("temporal", "assets.temporal not available yet"),
                                  ("graph", "assets.graph_features not available yet"),
                                  ("spatial", "no 2025 data for London, Madrid"),
                                  ("reload", "restart the backend: uvicorn backend.main:app")):
                steps[PIPELINE_STEPS.index(name)].update(status="skipped", seconds=0.8, message=message)
        return {"run_id": run_id, "started_at": started, "finished_at": finished, "status": status, "release": 1,
                "release_id": run_id if status == "success" else None,
                "failed_step": None, "error": None, "steps": steps, "new_data": new_data,
                "quality": {"files_checked": len(new_data), "files_rejected": 0, "problems": []},
                "data": {"fingerprint": "MAU000000000", "rows_clean": 0, "cities": 35, "year_max": 2025}
                if status == "success" else None,
                "model": {"trained": True, "promoted": True, "model_version": "hgb-MAU-MINH-HOA",
                          "mae_new": 0.0, "mae_current": None} if status == "success" else None}

    runs = [_failed_run(),
            run("20261116T034000Z", "2026-11-16T03:40:00Z", "2026-11-16T03:40:15Z", "no_new_data", []),
            run("20261116T031500Z", "2026-11-16T03:15:00Z", "2026-11-16T03:21:42Z", "success",
                [{"city": "Vienna", "year": 2025, "layer1_rows": 70}])]
    response = PipelineRunsResponse(**envelope_fields(), data=runs, total=3, returned=3, truncated=False)
    return {"_note": ILLUSTRATIVE_NOTE.format(team="pipeline (pipeline_history.jsonl)"), **_json(response)}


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
    _write("pipeline_runs.json", _illustrative_pipeline_runs())
    print(f"data_fingerprint {store.data_fingerprint}, rows {store.rows_loaded}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
