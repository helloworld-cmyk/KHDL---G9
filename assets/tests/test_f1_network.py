import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString

from assets import f1_network


class F1NetworkTests(unittest.TestCase):
    def edges(self):
        return gpd.GeoDataFrame({
            "edge_id": ["1_2_0", "2_3_0"],
            "osm_type": ["residential", None],
            "lanes": [2.0, np.nan],
            "maxspeed": [50.0, np.nan],
            "oneway": [False, None],
        }, geometry=[
            LineString([(16.0, 48.0), (16.02, 48.0)]),
            LineString([(16.02, 48.0), (16.04, 48.0)]),
        ], crs=4326)

    def test_edge_features_uses_midpoint_and_required_pipeline_fields(self):
        features = f1_network.edge_features(self.edges(), "Vienna")
        self.assertEqual(features.columns.tolist(), f1_network.FEATURE_COLUMNS)
        self.assertEqual(features["city"].tolist(), ["Vienna", "Vienna"])
        self.assertEqual(features["year"].tolist(), [2025, 2025])
        self.assertEqual(features["direction"].tolist(), ["Unknown", "Unknown"])
        self.assertEqual(features["flow_scope"].tolist(), ["unknown", "unknown"])
        self.assertEqual(features["osm_type"].tolist(), ["residential", "Unknown"])
        self.assertAlmostEqual(features.iloc[0]["lon"], 16.01, places=3)
        self.assertAlmostEqual(features.iloc[0]["lat"], 48.0, places=3)

    def test_prediction_output_preserves_edges_and_nulls_unsupported(self):
        with tempfile.TemporaryDirectory() as tmp:
            network = Path(tmp) / "network"
            output = Path(tmp) / "output"
            network.mkdir()
            self.edges().to_parquet(network / "vienna_edges.parquet", index=False)

            def fake_predict(bundle, features):
                return pd.DataFrame({
                    "predicted_aadt": [123.0, np.nan], "q10": [100.0, np.nan],
                    "q90": [200.0, np.nan], "trong_pham_vi": [True, False],
                    "model_version": bundle["model_version"],
                    "data_version": bundle["data_version"],
                })

            bundle = {"model_version": "test-v1", "data_version": "abc123"}
            with patch.object(f1_network, "predict_intervals", side_effect=fake_predict):
                result = f1_network.predict_city("Vienna", network, output, bundle)

            self.assertEqual(result.columns.tolist(),
                             [*f1_network.OUTPUT_COLUMNS, f1_network.LOW_CONFIDENCE_COLUMN,
                              f1_network.GEOMETRY_COLUMN])
            self.assertEqual(result["edge_id"].tolist(), ["1_2_0", "2_3_0"])
            self.assertTrue(result.loc[1, ["predicted_aadt", "q10", "q90"]].isna().all())
            persisted = pd.read_parquet(output / "vienna.parquet")
            self.assertEqual(len(persisted), 2)
            lines = shapely.from_wkb(persisted["geometry"].to_numpy())
            self.assertTrue(lines[0].equals(self.edges().geometry.iloc[0]))

    def test_large_city_predictions_keep_edge_order_and_values_across_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            network = Path(tmp)
            self.edges().to_parquet(network / "vienna_edges.parquet", index=False)

            def fake_predict(bundle, features):
                in_scope = features["osm_type"].eq("residential")
                point = (features["lon"] * 10).where(in_scope)
                return pd.DataFrame({
                    "predicted_aadt": point, "q10": point - 1, "q90": point + 1,
                    "trong_pham_vi": in_scope, "model_version": "test", "data_version": "v1",
                })

            with patch.object(f1_network, "predict_intervals", side_effect=fake_predict) as predict:
                expected = f1_network.predict_city("Vienna", network, network / "full", {})
                predict.reset_mock()
                with patch.object(f1_network, "PREDICTION_BATCH_SIZE", 1):
                    actual = f1_network.predict_city("Vienna", network, network / "batched", {})

            self.assertEqual([len(call.args[1]) for call in predict.call_args_list], [1, 1])
            pd.testing.assert_frame_equal(actual, expected)

    def test_points_are_clipped_and_noisy_road_types_flagged(self):
        out = pd.DataFrame({
            "osm_type": ["residential"] * 4 + ["primary"] * 2 + ["service"],
            "trong_pham_vi": [True] * 6 + [False],
            "predicted_aadt": [9000.0, 500.0, 600.0, 700.0, 5000.0, 6000.0, np.nan],
            "q10": [400.0] * 4 + [4000.0, 4000.0, np.nan],
            "q90": [1000.0] * 4 + [8000.0, 8000.0, np.nan],
        })
        # residential: 1 of 4 points outside its interval (25% > 5%) -> flagged; primary: none
        self.assertEqual(f1_network.low_confidence_groups(out).tolist(),
                         [True, True, True, True, False, False, False])
        clipped = out["predicted_aadt"].clip(lower=out["q10"], upper=out["q90"])
        self.assertEqual(clipped.iloc[0], 1000.0)
        self.assertTrue(np.isnan(clipped.iloc[6]))

    def test_rejects_duplicate_edge_ids(self):
        edges = self.edges()
        edges.loc[1, "edge_id"] = edges.loc[0, "edge_id"]
        with self.assertRaisesRegex(ValueError, "unique"):
            f1_network.edge_features(edges, "Vienna")


if __name__ == "__main__":
    unittest.main()
