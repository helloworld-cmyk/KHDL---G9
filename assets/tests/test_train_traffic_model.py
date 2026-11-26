"""Focused regression checks for model promotion and optional MLflow logging."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import pandas as pd

from assets import train_traffic_model as trainer


class _Run:
    def __init__(self, run_id: str = "fake-run-id") -> None:
        self.info = types.SimpleNamespace(run_id=run_id)


class _RunContext:
    def __init__(self, client, run_name: str) -> None:
        self.client = client
        self.run_name = run_name
        self.run = _Run()

    def __enter__(self):
        self.client.runs.append(self)
        return self.run

    def __exit__(self, *_exc):
        return False


class _FakeMlflow(types.ModuleType):
    def __init__(self, *, fail_artifact: bool = False) -> None:
        super().__init__("mlflow")
        self.fail_artifact = fail_artifact
        self.runs = []
        self.artifacts = []
        self.tags = []

    def set_tracking_uri(self, _uri):
        pass

    def set_experiment(self, _name):
        pass

    def start_run(self, *, run_name):
        return _RunContext(self, run_name)

    def log_params(self, _params):
        pass

    def log_metrics(self, _metrics):
        pass

    def set_tags(self, tags):
        self.tags.append(dict(tags))

    def log_artifact(self, path, artifact_path=None):
        path = Path(path)
        if self.fail_artifact:
            raise RuntimeError("simulated tracking outage")
        self.artifacts.append((path.name, artifact_path, path.read_bytes()))


def _training_frame() -> pd.DataFrame:
    rows = []
    for city_index, city in enumerate(("A", "B", "C")):
        for location_index in range(24):
            location_id = f"{city}-{location_index:03d}"
            for year in (2022, 2023):
                rows.append({
                    "city": city,
                    "location_id": location_id,
                    "year": year,
                    "direction": "both",
                    "metric_type": "AADT",
                    "value": 1500 + city_index * 500 + location_index * 37 + (year - 2022) * 25,
                    "data_kind": "observed",
                    "ml_label_ok": True,
                    "flow_scope": "whole_road",
                    "osm_type": ("primary", "secondary", "residential")[location_index % 3],
                    "osm_lanes": 1 + location_index % 3,
                    "osm_maxspeed": 30 + 10 * (location_index % 5),
                    "lon": 10 + city_index + location_index / 100,
                    "lat": 45 + city_index + location_index / 100,
                    "osm_oneway_implied": bool(location_index % 2),
                })
    return pd.DataFrame(rows)


class TrainTrafficModelTests(unittest.TestCase):
    def test_rejected_candidate_is_logged_separately_from_active_model(self):
        fake_mlflow = _FakeMlflow()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_path = root / "traffic.parquet"
            output_dir = root / "outputs" / "ml"
            _training_frame().to_parquet(data_path, index=False)
            env = {"MLFLOW_TRACKING_URI": "file:fake"}

            with patch.dict(sys.modules, {"mlflow": fake_mlflow}), patch.dict(os.environ, env):
                first = trainer.train(data_path, output_dir, run_id="first")
                first_model_bytes = (output_dir / "model_pipeline.joblib").read_bytes()
                second = trainer.train(data_path, output_dir, run_id="second")

            self.assertTrue(first["promoted"])
            self.assertFalse(second["promoted"])
            self.assertEqual(second["model_version"], "hgb-first")
            self.assertEqual((output_dir / "model_pipeline.joblib").read_bytes(), first_model_bytes)
            summary = json.loads((output_dir / "train_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(
                set(summary),
                {"run_at", "data_version", "n_rows", "n_train_rows", "n_test_rows", "mae_new",
                 "rmse_new", "r2_log10_new", "baseline_mae", "mae_current", "promoted", "reason",
                 "model_version", "mlflow_run_id"},
            )
            self.assertEqual(summary["mlflow_run_id"], "fake-run-id")

            rejected_run = fake_mlflow.runs[-1]
            self.assertEqual(rejected_run.run_name, "hgb-second")
            self.assertEqual(fake_mlflow.tags[-1]["candidate_model_version"], "hgb-second")
            self.assertEqual(fake_mlflow.tags[-1]["active_model_version"], "hgb-first")
            self.assertEqual(fake_mlflow.tags[-1]["promoted"], "False")

            artifacts = {(name, artifact_path): payload
                         for name, artifact_path, payload in fake_mlflow.artifacts[-3:]}
            candidate_schema = json.loads(artifacts[("model_schema.json", "candidate")])
            active_schema = json.loads(artifacts[("active_model_schema.json", "active")])
            self.assertEqual(candidate_schema["model_version"], "hgb-second")
            self.assertEqual(active_schema["model_version"], "hgb-first")

    def test_mlflow_failure_is_swallowed_and_returns_none(self):
        fake_mlflow = _FakeMlflow(fail_artifact=True)
        summary = {"model_version": "active", "mae_new": 1.0, "rmse_new": 1.0,
                   "r2_log10_new": 0.5, "baseline_mae": 2.0, "mae_current": None,
                   "promoted": False, "reason": "not_better"}
        schema = {"model_version": "candidate", "data_version": "data-v1"}
        with patch.dict(sys.modules, {"mlflow": fake_mlflow}), patch.dict(
                os.environ, {"MLFLOW_TRACKING_URI": "file:fake"}):
            with tempfile.TemporaryDirectory() as temp_dir:
                candidate_path = Path(temp_dir) / "candidate.joblib"
                joblib.dump({"model": "candidate"}, candidate_path)
                with contextlib.redirect_stderr(io.StringIO()):
                    run_id = trainer.log_to_mlflow(
                        summary,
                        {"r2_original_scale": 0.5},
                        {"seed": 42},
                        {"pipeline": "candidate"},
                        schema,
                        {"model_version": "active"},
                    )
        self.assertIsNone(run_id)

    def test_training_continues_when_mlflow_artifact_logging_fails(self):
        fake_mlflow = _FakeMlflow(fail_artifact=True)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_path = root / "traffic.parquet"
            output_dir = root / "outputs" / "ml"
            _training_frame().to_parquet(data_path, index=False)
            with patch.dict(sys.modules, {"mlflow": fake_mlflow}), patch.dict(
                    os.environ, {"MLFLOW_TRACKING_URI": "file:fake"}):
                with contextlib.redirect_stderr(io.StringIO()):
                    report = trainer.train(data_path, output_dir, run_id="tracking-fails")

            summary = json.loads((output_dir / "train_summary.json").read_text(encoding="utf-8"))
            self.assertTrue(report["promoted"])
            self.assertTrue((output_dir / "model_pipeline.joblib").is_file())
            self.assertTrue((output_dir / "predictions.parquet").is_file())
            self.assertIsNone(summary["mlflow_run_id"])

    def test_mlflow_is_skipped_when_tracking_uri_is_unset(self):
        with patch.dict(os.environ, {}, clear=True):
            run_id = trainer.log_to_mlflow({}, {}, {}, {}, {}, None)
        self.assertIsNone(run_id)


if __name__ == "__main__":
    unittest.main()
