import unittest

import pandas as pd

from assets.f1_cv import _score_rows, make_folds, summarize_oof


class F1CrossValidationTests(unittest.TestCase):
    def test_folds_are_deterministic_and_keep_same_osmid_together(self):
        stations = pd.DataFrame({
            "city": ["Vienna"] * 6,
            "location_id": [f"s{i}" for i in range(6)],
            "osmid": ["shared", "shared", None, None, "other", "last"],
            "lon": [16.0, 16.001, 16.1, 16.2, 16.3, 16.4],
            "lat": [48.0, 48.001, 48.1, 48.2, 48.3, 48.4],
            "osm_type": ["residential"] * 6,
        })
        first = make_folds(stations)
        second = make_folds(stations)
        pd.testing.assert_frame_equal(first, second)
        self.assertEqual(first.loc[:1, "fold"].nunique(), 1)
        self.assertEqual(first.loc[:1, "fold_loco"].nunique(), 1)

    def test_fold_assignment_rejects_duplicate_station_keys(self):
        stations = pd.DataFrame({
            "city": ["Vienna", "Vienna"], "location_id": ["s1", "s1"],
            "osmid": [1, 1], "lon": [16.0, 16.0], "lat": [48.0, 48.0],
            "osm_type": ["residential", "residential"],
        })
        with self.assertRaisesRegex(ValueError, "one row per independent station"):
            make_folds(stations)

    def test_score_reports_coverage_and_scope_by_road_type(self):
        predictions = pd.DataFrame({
            "city": ["Vienna", "Vienna", "Oslo"],
            "location_id": ["a", "b", "c"],
            "osm_type": ["residential", "rare", "residential"],
            "y_log10": [3.0, 3.0, 3.0],
            "pred_log10": [3.1, 2.9, 3.0],
            "q10_log10": [2.8, 3.1, 2.8],
            "q90_log10": [3.2, 3.3, 3.2],
            "q_hat_log10": [0.1, 0.1, 0.1],
        })
        rows = _score_rows(predictions, {"residential": 40, "rare": 4}, "spatial_cv", "pooled")
        overall = next(row for row in rows if row["scope"] == "overall")
        rare = next(row for row in rows if row["osm_type"] == "rare")
        self.assertAlmostEqual(overall["coverage_pct"], 200 / 3)
        self.assertTrue(rare["trong_pham_vi"] is False)
        self.assertEqual(rare["n_locations"], 1)

    def test_oof_summary_counts_loco_train_without_held_city(self):
        stations = pd.DataFrame({
            "city": ["A", "A", "B", "B"],
            "location_id": ["a1", "a2", "b1", "b2"],
            "osm_type": ["residential"] * 4,
        })
        folds = stations.assign(fold=[0, 0, 1, 1], fold_loco=[0, 0, 1, 1])
        rows = []
        for evaluation in ("spatial_cv", "loco_cv"):
            for fold, city, location in ((0, "A", "a1"), (0, "A", "a2"),
                                         (1, "B", "b1"), (1, "B", "b2")):
                rows.append({
                    "evaluation": evaluation, "fold": str(fold), "city": city,
                    "location_id": location, "osm_type": "residential",
                    "y_log10": 3.0, "pred_log10": 3.1,
                    "q10_log10": 2.8, "q90_log10": 3.2, "q_hat_log10": 0.1,
                })
        report = summarize_oof(pd.DataFrame(rows), stations, folds, "v1", "data1")
        city_a = report[(report.evaluation == "loco_cv") & (report.fold == "pooled") &
                        (report.scope == "city_osm_type") & (report.city == "A")].iloc[0]
        self.assertEqual(city_a.n_train_locations, 2)
        self.assertFalse(city_a.trong_pham_vi)
        self.assertFalse(city_a.coverage_reliable)
        self.assertEqual(city_a.model_version, "v1")


if __name__ == "__main__":
    unittest.main()
