"""Small self-contained tests for assets.temporal (LO-1.2).

Uses only synthetic parquet fixtures in temporary directories; never reads
``harmonized_traffic_data/``.

Run from the repository root::

    python -m unittest discover -s assets/tests -v
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from assets.temporal import EXIT_ERROR, EXIT_OK, EXIT_SKIP, file_fingerprint, main

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_synthetic_traffic(
    years: list[int],
    n_stations: int = 12,
    include_aawt: bool = True,
    include_excluded: bool = True,
) -> pd.DataFrame:
    """Build a small traffic_clean-compatible DataFrame for unit tests."""
    rows: list[dict] = []
    for st_idx in range(n_stations):
        loc_id = f"Z{st_idx:03d}"
        base_aadt = 5000.0 + st_idx * 400.0
        for yr in years:
            factor = 0.85 if yr == 2020 else (0.93 if yr == 2021 else 1.0 + 0.01 * (yr - 2019))
            rows.append(
                {
                    "city": "Zurich",
                    "country": "Switzerland",
                    "year": yr,
                    "location_id": loc_id,
                    "location_id_kind": "source_id",
                    "direction": "in",
                    "metric_type": "AADT",
                    "value": round(base_aadt * factor, 1),
                    "data_kind": "observed",
                    "flow_scope": "one_direction",
                    "osm_type": "primary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": pd.NA,
                    "coverage_known": False,
                    "quality_flags": "",
                    "ml_label_ok": True,
                    "lon": 8.54 + st_idx * 0.001,
                    "lat": 47.37 + st_idx * 0.001,
                }
            )
            if include_aawt:
                rows.append(
                    {
                        "city": "Zurich",
                        "country": "Switzerland",
                        "year": yr,
                        "location_id": loc_id,
                        "location_id_kind": "source_id",
                        "direction": "in",
                        "metric_type": "AAWT",
                        "value": round(base_aadt * factor * 1.08, 1),
                        "data_kind": "observed",
                        "flow_scope": "one_direction",
                        "osm_type": "primary",
                        "osm_lanes": 2.0,
                        "osm_maxspeed": 50.0,
                        "months_covered": 12,
                        "coverage_known": True,
                        "quality_flags": "",
                        "ml_label_ok": True,
                        "lon": 8.54 + st_idx * 0.001,
                        "lat": 47.37 + st_idx * 0.001,
                    }
                )

    if include_excluded:
        rows.extend(
            [
                {
                    "city": "Amsterdam",
                    "country": "Netherlands",
                    "year": 2022,
                    "location_id": "A001",
                    "location_id_kind": "source_id",
                    "direction": "both",
                    "metric_type": "AADT_modelled",
                    "value": 9000.0,
                    "data_kind": "modelled",
                    "flow_scope": "unknown",
                    "osm_type": "primary",
                    "osm_lanes": np.nan,
                    "osm_maxspeed": 50.0,
                    "months_covered": pd.NA,
                    "coverage_known": False,
                    "quality_flags": "",
                    "ml_label_ok": False,
                    "lon": 4.90,
                    "lat": 52.37,
                },
                {
                    "city": "Copenhagen",
                    "country": "Denmark",
                    "year": 2022,
                    "location_id": "C001",
                    "location_id_kind": "source_id",
                    "direction": "both",
                    "metric_type": "AADT",
                    "value": 8000.0,
                    "data_kind": "observed",
                    "flow_scope": "whole_road",
                    "osm_type": "primary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": pd.NA,
                    "coverage_known": False,
                    "quality_flags": "not_for_trend",
                    "ml_label_ok": True,
                    "lon": 12.57,
                    "lat": 55.68,
                },
                {
                    "city": "Geneva",
                    "country": "Switzerland",
                    "year": 2022,
                    "location_id": "G001",
                    "location_id_kind": "source_id",
                    "direction": "in",
                    "metric_type": "AADT",
                    "value": 7000.0,
                    "data_kind": "observed",
                    "flow_scope": "one_direction",
                    "osm_type": "secondary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": pd.NA,
                    "coverage_known": False,
                    "quality_flags": "id_not_stable_across_years",
                    "ml_label_ok": True,
                    "lon": 6.14,
                    "lat": 46.20,
                },
                {
                    "city": "Zurich",
                    "country": "Switzerland",
                    "year": 2022,
                    "location_id": "Z_LOWCOV",
                    "location_id_kind": "source_id",
                    "direction": "in",
                    "metric_type": "AADT",
                    "value": 5000.0,
                    "data_kind": "observed",
                    "flow_scope": "one_direction",
                    "osm_type": "primary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": 5,
                    "coverage_known": True,
                    "quality_flags": "",
                    "ml_label_ok": True,
                    "lon": 8.55,
                    "lat": 47.38,
                },
                {
                    "city": "Zurich",
                    "country": "Switzerland",
                    "year": 2022,
                    "location_id": "Z_MOVED",
                    "location_id_kind": "source_id",
                    "direction": "in",
                    "metric_type": "AADT",
                    "value": 5000.0,
                    "data_kind": "observed",
                    "flow_scope": "one_direction",
                    "osm_type": "primary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": 12,
                    "coverage_known": True,
                    "quality_flags": "station_moved",
                    "ml_label_ok": True,
                    "lon": 8.55,
                    "lat": 47.38,
                },
                {
                    "city": "Zurich",
                    "country": "Switzerland",
                    "year": 2022,
                    "location_id": "Z000",
                    "location_id_kind": "source_id",
                    "direction": "in",
                    "metric_type": "TR_AADT",
                    "value": 300.0,
                    "data_kind": "observed",
                    "flow_scope": "one_direction",
                    "osm_type": "primary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": 12,
                    "coverage_known": True,
                    "quality_flags": "",
                    "ml_label_ok": True,
                    "lon": 8.54,
                    "lat": 47.37,
                },
            ]
        )
        for yr in (2023, 2024):
            rows.append(
                {
                    "city": "NewShortCity",
                    "country": "Testland",
                    "year": yr,
                    "location_id": "N001",
                    "location_id_kind": "source_id",
                    "direction": "both",
                    "metric_type": "AADT",
                    "value": 4500.0,
                    "data_kind": "observed",
                    "flow_scope": "whole_road",
                    "osm_type": "tertiary",
                    "osm_lanes": 2.0,
                    "osm_maxspeed": 50.0,
                    "months_covered": 10,
                    "coverage_known": True,
                    "quality_flags": "",
                    "ml_label_ok": True,
                    "lon": 10.0,
                    "lat": 50.0,
                }
            )

    frame = pd.DataFrame(rows)
    frame["months_covered"] = frame["months_covered"].astype("Int64")
    frame["coverage_known"] = frame["coverage_known"].astype("boolean")
    frame["ml_label_ok"] = frame["ml_label_ok"].astype(bool)
    return frame


class TestTemporalCLI(unittest.TestCase):
    def test_exit_0_with_2025_and_exclusion_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            inp = tmp_path / "traffic_2017_2025.parquet"
            out = tmp_path / "out"
            _make_synthetic_traffic(years=list(range(2017, 2026))).to_parquet(inp, index=False)
            expected_fp = file_fingerprint(inp)

            proc = subprocess.run(
                [sys.executable, "-m", "assets.temporal", "--input", str(inp), "--output", str(out)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, EXIT_OK, msg=proc.stderr)

            panel = pd.read_parquet(out / "temporal_panel.parquet")
            mk = pd.read_parquet(out / "station_mann_kendall_theil_sen.parquet")
            audit = pd.read_csv(out / "city_temporal_audit_35_cities.csv")
            summary = json.loads((out / "temporal_summary.json").read_text(encoding="utf-8"))

            self.assertEqual(summary["data_version"], expected_fp)
            self.assertEqual(panel["data_version"].unique().tolist(), [expected_fp])
            self.assertEqual(max(r["year"] for r in summary["by_city_year"]), 2025)
            self.assertFalse(mk.empty)

            self.assertNotIn("Amsterdam", set(panel["city"]))
            self.assertNotIn("Copenhagen", set(panel["city"]))
            self.assertNotIn("Geneva", set(panel["city"]))
            self.assertNotIn("Z_LOWCOV", set(panel["location_id"]))
            self.assertNotIn("Z_MOVED", set(panel["location_id"]))
            self.assertNotIn("TR_AADT", set(panel["metric_type"]))

            audit_by_city = audit.set_index("city")
            self.assertEqual(audit_by_city.loc["Amsterdam", "reason"], "1_exclude_modelled")
            self.assertEqual(
                audit_by_city.loc["Copenhagen", "reason"], "6_exclude_flag_not_for_trend"
            )
            self.assertEqual(
                audit_by_city.loc["Geneva", "reason"], "7_exclude_flag_id_not_stable"
            )
            self.assertEqual(
                audit_by_city.loc["NewShortCity", "tier"], "Excluded (Short / Unstable ID)"
            )

            comp_row = summary["aadt_vs_aawt_comparison"][0]
            self.assertIsNotNone(comp_row["index_2025_AADT"])
            self.assertIsNotNone(comp_row["ratio_AAWT_AADT_2025"])

    def test_exit_0_without_2025(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            inp = tmp_path / "traffic_upto_2024.parquet"
            out = tmp_path / "out"
            _make_synthetic_traffic(years=list(range(2017, 2025))).to_parquet(inp, index=False)
            expected_fp = file_fingerprint(inp)

            code = main(["--input", str(inp), "--output", str(out)])
            self.assertEqual(code, EXIT_OK)

            panel = pd.read_parquet(out / "temporal_panel.parquet")
            summary = json.loads((out / "temporal_summary.json").read_text(encoding="utf-8"))

            self.assertEqual(summary["data_version"], expected_fp)
            self.assertEqual(panel["data_version"].unique().tolist(), [expected_fp])
            self.assertEqual(int(panel["year"].max()), 2024)
            self.assertEqual(max(r["year"] for r in summary["by_city_year"]), 2024)

            comp_row = summary["aadt_vs_aawt_comparison"][0]
            self.assertIsNone(comp_row["index_2025_AADT"])
            self.assertIsNone(comp_row["index_2025_AAWT"])
            self.assertIsNone(comp_row["ratio_AAWT_AADT_2025"])

    def test_determinism_two_runs_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            inp = tmp_path / "traffic.parquet"
            out1 = tmp_path / "run1"
            out2 = tmp_path / "run2"
            _make_synthetic_traffic(years=list(range(2017, 2025))).to_parquet(inp, index=False)

            self.assertEqual(main(["--input", str(inp), "--output", str(out1)]), EXIT_OK)
            self.assertEqual(main(["--input", str(inp), "--output", str(out2)]), EXIT_OK)

            assert_frame_equal(
                pd.read_parquet(out1 / "temporal_panel.parquet"),
                pd.read_parquet(out2 / "temporal_panel.parquet"),
            )
            self.assertEqual(
                (out1 / "temporal_summary.json").read_text(encoding="utf-8"),
                (out2 / "temporal_summary.json").read_text(encoding="utf-8"),
            )

    def test_exit_10_when_insufficient_years_or_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            short_inp = tmp_path / "short.parquet"
            out = tmp_path / "out_short"
            _make_synthetic_traffic(
                years=[2022, 2023, 2024],
                n_stations=12,
                include_aawt=False,
                include_excluded=False,
            ).to_parquet(short_inp, index=False)

            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "assets.temporal",
                    "--input",
                    str(short_inp),
                    "--output",
                    str(out),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, EXIT_SKIP)
            stdout_lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
            self.assertEqual(len(stdout_lines), 1)
            self.assertIn("skipped:", stdout_lines[0])
            self.assertFalse((out / "temporal_summary.json").exists())

            empty_inp = tmp_path / "empty.parquet"
            _make_synthetic_traffic(years=[2022], n_stations=1).iloc[0:0].to_parquet(
                empty_inp, index=False
            )
            self.assertEqual(
                main(["--input", str(empty_inp), "--output", str(tmp_path / "out_empty")]),
                EXIT_SKIP,
            )

    def test_exit_1_on_missing_file_or_missing_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out = tmp_path / "out"

            proc_missing = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "assets.temporal",
                    "--input",
                    str(tmp_path / "missing.parquet"),
                    "--output",
                    str(out),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_missing.returncode, EXIT_ERROR)
            self.assertIn("temporal error:", proc_missing.stderr)

            bad_inp = tmp_path / "bad_schema.parquet"
            pd.DataFrame({"city": ["Zurich"], "year": [2024]}).to_parquet(bad_inp, index=False)
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "assets.temporal",
                    "--input",
                    str(bad_inp),
                    "--output",
                    str(out),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, EXIT_ERROR)
            self.assertIn("missing required columns", proc_bad.stderr)


if __name__ == "__main__":
    unittest.main()
