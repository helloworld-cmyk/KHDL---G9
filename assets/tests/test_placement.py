import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pandas as pd

from assets import placement
from pipeline.utils.fingerprint import file_fingerprint


class PlacementTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.traffic = self.root / "traffic.parquet"
        self.lengths = self.root / "lengths.csv"
        self.output = self.root / "placement"
        self.allocation = self.output / "allocation.csv"

        roads, traffic = [], []
        for city in placement.CITIES:
            for tier, tags in placement.TIERS.items():
                tag = tags[0]
                roads.append((city, tag, 10.0))
                for counter in range(10 if tier == "primary" else 2):
                    traffic.append((city, f"{tier}-{counter}", 2025, "both", "AADT", 100 + 20 * counter,
                                    True, 12, tag, 15.0, 47.0))
        traffic.extend([
            ("Vienna", "old", 2024, "both", "AADT", 6000, True, 12, "primary", 15.0, 47.0),
            ("Vienna", "weekday", 2025, "both", "AAWT", 6000, True, 12, "primary", 15.0, 47.0),
        ])
        self.road_table = pd.DataFrame(roads, columns=["city", "loai", "km"])
        self.road_table.to_csv(self.lengths, index=False)
        pd.DataFrame(traffic, columns=placement.TRAFFIC_COLUMNS).to_parquet(self.traffic, index=False)

    def cli(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return placement.main([
                "--input", str(self.traffic), "--road-lengths", str(self.lengths),
                "--output", str(self.output), *args,
            ])

    def test_csv_schema_and_pooled_sd_are_reproducible(self):
        self.assertEqual(self.cli("--budget", "7"), 0)
        original = self.allocation.read_bytes()
        result = pd.read_csv(self.allocation)
        self.assertEqual(list(result.columns), placement.OUTPUT_COLUMNS)
        self.assertEqual(len(result), 24)
        self.assertEqual(set(result.data_version), {file_fingerprint(self.traffic)})
        grouped = result.groupby("city")
        self.assertTrue(grouped["n_nen_them"].sum().eq(7).all())
        self.assertTrue(grouped["ty_le_km"].sum().between(0.999999, 1.000001).all())
        local = result[result.tang.eq("primary")]
        self.assertTrue(local["n_may_hien_co"].eq(10).all())
        self.assertTrue(local["nguon_sd"].eq("thanh_pho").all())
        pooled = result[result.tang.eq("residential")]
        self.assertTrue(pooled["nguon_sd"].eq("gop").all())
        self.assertAlmostEqual(pooled["sd_aadt"].iat[0], pd.Series([100, 120] * 4).std())
        self.assertEqual(self.cli("--budget", "7"), 0)
        self.assertEqual(self.allocation.read_bytes(), original)

    def test_f5_uses_matching_year_and_rejects_wrong_input_version(self):
        review_path = self.root / "review.parquet"
        version = file_fingerprint(self.traffic)
        review = pd.DataFrame([
            ("Vienna", "primary-0", 2025, "AADT", "tin_cay", version),
            ("Vienna", "primary-1", 2025, "AADT", "dung_duoc_co_ghi_chu", version),
            ("Vienna", "primary-2", 2025, "AADT", "khong_nen_dung", version),
            ("Zurich", "primary-0", 2024, "AADT", "khong_nen_dung", version),
        ], columns=placement.STATION_KEY + ["metric_type", "muc_tin_cay", "data_version"])
        review.to_parquet(review_path, index=False)
        self.assertEqual(self.cli("--station-review", str(review_path), "--budget", "2"), 0)
        original = self.allocation.read_bytes()
        table = pd.read_csv(self.allocation).set_index(["city", "tang"])
        self.assertEqual(table.loc[("Vienna", "primary"), "n_may_hien_co"], 2)
        self.assertEqual(table.loc[("Zurich", "primary"), "n_may_hien_co"], 10)
        self.assertEqual(table.loc[("Vienna", "motorway_trunk"), "n_nen_them"], 1)
        self.assertTrue(pd.isna(table.loc[("Vienna", "motorway_trunk"), "phuong_sai_giam"]))

        review.assign(data_version="old-version").to_parquet(review_path, index=False)
        self.assertEqual(self.cli("--station-review", str(review_path)), 1)
        self.assertEqual(self.allocation.read_bytes(), original)

    def test_missing_city_road_lengths_returns_10(self):
        self.road_table[self.road_table.city.ne("Oslo")].to_csv(self.lengths, index=False)
        self.assertEqual(self.cli(), 10)
        self.assertFalse(self.allocation.exists())


if __name__ == "__main__":
    unittest.main()
