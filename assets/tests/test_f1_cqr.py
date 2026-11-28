"""Self-contained checks for the fixed-holdout CQR layer used by F1."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from assets import f1_cqr, train_traffic_model as trainer


def _frame() -> pd.DataFrame:
    rows = []
    for city_i, city in enumerate(("CityA", "CityB", "CityC")):
        for location_i in range(20):
            location_id = f"{city}-{location_i:03d}"
            for year in (2023, 2024):
                rows.append({
                    "city": city,
                    "location_id": location_id,
                    "year": year,
                    "direction": "both",
                    "metric_type": "AADT",
                    "value": 1200 + city_i * 500 + location_i * 31 + (year - 2023) * 20,
                    "data_kind": "observed",
                    "ml_label_ok": True,
                    "flow_scope": "whole_road",
                    "osm_type": ("primary", "secondary", "residential")[location_i % 3],
                    "osm_lanes": 1 + location_i % 3,
                    "osm_maxspeed": 30 + 10 * (location_i % 4),
                    "lon": 8 + city_i + location_i / 100,
                    "lat": 45 + city_i + location_i / 100,
                    "osm_oneway_implied": bool(location_i % 2),
                })
    return pd.DataFrame(rows)


class F1CqrTests(unittest.TestCase):
    def test_calibration_assignment_is_stable_for_all_years_of_a_location(self):
        keys = ["CityA::station-1", "CityA::station-2", "CityB::station-3"]
        first = f1_cqr.calibration_location_keys(keys)
        second = f1_cqr.calibration_location_keys(reversed(keys))
        self.assertEqual(first, second)
        self.assertTrue(first.issubset(set(keys)))

    def test_cqr_score_and_finite_sample_quantile(self):
        scores = f1_cqr.cqr_scores([1.0, 2.0, 4.0], [0.0, 2.5, 3.0], [2.0, 3.0, 5.0])
        np.testing.assert_allclose(scores, [-1.0, 0.5, -1.0])
        self.assertEqual(f1_cqr.conformal_qhat([0, 1, 2, 3], alpha=0.2), 3.0)
        with self.assertRaises(ValueError):
            f1_cqr.conformal_qhat([])

    def test_unknown_and_rare_road_types_are_out_of_scope(self):
        self.assertFalse(f1_cqr.is_in_scope_road_type("Unknown", 200))
        self.assertFalse(f1_cqr.is_in_scope_road_type("residential", 29))
        self.assertTrue(f1_cqr.is_in_scope_road_type("residential", 30))

    def test_network_features_use_training_category_encoding(self):
        raw = pd.DataFrame([{
            "city": "Vienna", "year": 2025, "direction": None, "flow_scope": "unknown",
            "osm_type": "residential", "osm_lanes": 2, "osm_maxspeed": 30,
            "osm_oneway_implied": True, "lon": 16.3, "lat": 48.2,
        }])
        prepared = f1_cqr.prepare_model_features(raw)
        self.assertEqual(prepared.loc[0, "direction"], "Unknown")
        self.assertEqual(prepared.loc[0, "osm_oneway_implied"], "yes")
        with self.assertRaises(ValueError):
            f1_cqr.prepare_model_features(raw.drop(columns="lon"))

    def test_prediction_scope_nulls_unsupported_road_types(self):
        class ConstantRegressor:
            def predict(self, frame):
                return np.zeros(len(frame))

        frame = pd.DataFrame([
            {"city": "Vienna", "year": 2025, "direction": "Unknown", "flow_scope": "unknown",
             "osm_type": road_type, "osm_lanes": 2, "osm_maxspeed": 30,
             "osm_oneway_implied": False, "lon": 16.3, "lat": 48.2}
            for road_type in ("residential", "service")
        ])
        bundle = {
            "point_bundle": {"pipeline": ConstantRegressor(), "smearing_factor": 1.0},
            "lower_pipeline": ConstantRegressor(), "upper_pipeline": ConstantRegressor(),
            "q_hat": 0.1, "model_version": "hgb-cqr-test", "data_version": "test-data",
            "in_scope_osm_types": ["residential"],
        }
        result = f1_cqr.predict_intervals(bundle, frame)
        self.assertEqual(result.trong_pham_vi.tolist(), [True, False])
        self.assertTrue(pd.isna(result.loc[1, "predicted_aadt"]))
        self.assertTrue(pd.isna(result.loc[1, "q10"]))
        self.assertLessEqual(result.loc[0, "q10"], result.loc[0, "q90"])

    def test_fit_validate_uses_fixed_holdout_and_writes_interval_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_path = root / "traffic.parquet"
            ml_dir = root / "ml"
            output_dir = root / "network_aadt"
            ml_dir.mkdir()
            source = _frame()
            source.to_parquet(data_path, index=False)

            test_locations = (source[["city", "location_id"]].drop_duplicates()
                              .groupby("city", group_keys=False).head(5))
            test_locations.to_csv(ml_dir / "test_locations.csv", index=False)
            test_keys = set(test_locations.city + "::" + test_locations.location_id)
            loaded = trainer.load_training_data(data_path)
            train = loaded.loc[~trainer._location_keys(loaded).isin(test_keys)].copy()
            point_pipeline = trainer.make_pipeline(seed=42)
            with f1_cqr.threadpool_limits(limits=1):
                point_pipeline.fit(train[trainer.FEATURES], np.log10(train.value.to_numpy()))
            data_version = trainer.data_fingerprint(data_path)
            model_version = "hgb-test-run"
            joblib.dump({"pipeline": point_pipeline, "features": trainer.FEATURES,
                         "target_transform": "log10", "smearing_factor": 1.0},
                        ml_dir / "model_pipeline.joblib")
            schema = trainer.make_model_schema(train, model_version, data_version,
                                               "2026-11-24T00:00:00Z")
            (ml_dir / "model_schema.json").write_text(json.dumps(schema), encoding="utf-8")
            (ml_dir / "train_summary.json").write_text(json.dumps({
                "model_version": model_version, "data_version": data_version,
                "n_test_rows": int(loaded.loc[
                    trainer._location_keys(loaded).isin(test_keys)].shape[0]),
            }), encoding="utf-8")

            metadata = f1_cqr.fit_and_validate(data_path, ml_dir, output_dir)
            metrics = pd.read_csv(output_dir / "danh_gia.csv")
            predictions = pd.read_parquet(output_dir / "cqr_fixed_test_predictions.parquet")
            bundle = joblib.load(output_dir / "cqr_model.joblib")

            self.assertEqual(metadata["n_test_rows"], len(predictions))
            self.assertEqual(len(predictions), int(loaded.loc[
                trainer._location_keys(loaded).isin(test_keys)].shape[0]))
            self.assertIn("all", set(metrics.osm_type))
            self.assertTrue((predictions.q10 <= predictions.q90).all())
            self.assertTrue(np.isfinite(bundle["q_hat"]))
            self.assertTrue(set(predictions.model_version) == {metadata["model_version"]})


if __name__ == "__main__":
    unittest.main()
