"""Self-contained unit tests for assets.station_review (HU-2.2).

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

from assets.station_review import (
    CITY_REVIEW_COLUMNS,
    EXIT_ERROR,
    EXIT_OK,
    EXIT_SKIP,
    STATION_REVIEW_COLUMNS,
    compute_data_version,
    main,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_row(
    city: str,
    location_id: str,
    year: int,
    value: float,
    *,
    direction: str = "both",
    metric_type: str = "AADT",
    data_kind: str = "observed",
    location_id_kind: str = "source_id",
    months_covered: int | None = None,
    n_valid_days: int | None = None,
    n_expected_days: int | None = None,
    coverage_known: bool = False,
    quality_flags: str = "",
) -> dict:
    return {
        "city": city,
        "country": "TestLand",
        "year": year,
        "location_id": location_id,
        "location_id_kind": location_id_kind,
        "direction": direction,
        "metric_type": metric_type,
        "value": value,
        "data_kind": data_kind,
        "flow_scope": "whole_road",
        "osm_type": "primary",
        "lon": 10.0,
        "lat": 50.0,
        "months_covered": pd.NA if months_covered is None else months_covered,
        "n_valid_days": pd.NA if n_valid_days is None else n_valid_days,
        "n_expected_days": pd.NA if n_expected_days is None else n_expected_days,
        "coverage_known": coverage_known,
        "quality_flags": quality_flags,
    }


def _make_synthetic_dataset(max_year: int = 2025) -> pd.DataFrame:
    """Build synthetic multi-city dataset exercising all 7 signals and 4 trust levels."""
    rows: list[dict] = []
    years = [y for y in (2022, 2023, 2024, 2025) if y <= max_year]

    # City A: 12 direct stations (MAD == 0 across baseline stations to verify scale_floor=0.013)
    for idx in range(1, 13):
        lid = f"A{idx:02d}"
        for yr in years:
            val = 10_000.0
            qflag = ""
            # A01 spikes 2x in 2023 and 2x again in 2024 -> 2 lech_nam_truoc flags -> can_kiem_tra=True
            if lid == "A01" and yr == 2023:
                val = 20_000.0
            elif lid == "A01" and yr == 2024:
                val = 40_000.0
            # A02 has a tiny +5% shift in 2024 (below 3.5*0.013=0.0455 log10 threshold)
            if lid == "A02" and yr == 2024:
                val = 10_500.0
            # A03 has station_moved flag
            if lid == "A03":
                qflag = "station_moved"
            # A04 has carried_forward (khong_do_truc_tiep)
            if lid == "A04" and yr == 2024:
                qflag = "carried_forward"
            # A05 has multi_geometry_id (nhieu_vi_tri -> khong_nen_dung)
            if lid == "A05" and yr == 2024:
                qflag = "multi_geometry_id"
            # A06 has out-of-range value 1.0 (gia_tri_bat_thuong -> khong_nen_dung)
            if lid == "A06" and yr == 2024:
                val = 1.0
            # A07 only appears in 2022 and 2024 (missing 2023 -> xuat_hien_bien_mat)
            if lid == "A07" and yr == 2023:
                continue
            rows.append(_make_row("CityA", lid, yr, val, quality_flags=qflag))

        # Component metric row must be ignored when selecting primary metric
        rows.append(
            _make_row("CityA", lid, years[-1], 500.0, metric_type="TR_AADT")
        )

    # Multi-direction station in CityA: direction in is clean, direction out spikes 2.5x in 2024
    for yr in years:
        rows.append(_make_row("CityA", "A_DIR", yr, 5000.0, direction="in"))
        out_val = 12_500.0 if yr == 2024 else 5000.0
        rows.append(_make_row("CityA", "A_DIR", yr, out_val, direction="out"))

    # City B: coverage_known == True with consecutive low coverage and isolated low coverage
    for idx in range(1, 5):
        lid = f"B{idx:02d}"
        for yr in years:
            mc = 12
            n_val = 365
            if lid == "B01" and yr in (2023, 2024):
                mc = 6
                n_val = 180
            elif lid == "B02" and yr in (2022, 2024):
                mc = 7
                n_val = 210
            rows.append(
                _make_row(
                    "CityB",
                    lid,
                    yr,
                    8000.0,
                    months_covered=mc,
                    n_valid_days=n_val,
                    n_expected_days=365,
                    coverage_known=True,
                )
            )

    # City C: single-year city with unknown coverage -> chua_du_thong_tin
    rows.append(_make_row("CityC", "C01", 2023, 6000.0, coverage_known=False))

    # City D: modelled city -> chua_du_thong_tin with khong_do_truc_tiep in signals
    rows.append(
        _make_row(
            "CityD",
            "D01",
            2023,
            9500.0,
            metric_type="AADT_modelled",
            data_kind="modelled",
            coverage_known=False,
        )
    )

    df = pd.DataFrame(rows)
    df["months_covered"] = df["months_covered"].astype("Int64")
    df["n_valid_days"] = df["n_valid_days"].astype("Int64")
    df["n_expected_days"] = df["n_expected_days"].astype("Int64")
    df["coverage_known"] = df["coverage_known"].astype("boolean")
    return df


class StationReviewTests(unittest.TestCase):
    def test_outputs_signals_trust_levels_and_inspection_rules(self) -> None:
        df = _make_synthetic_dataset(max_year=2025)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            in_path = tmp_dir / "traffic_clean.parquet"
            out_dir = tmp_dir / "out"
            df.to_parquet(in_path, index=False)

            rc = main(["--input", str(in_path), "--output", str(out_dir)])
            self.assertEqual(rc, EXIT_OK)

            st_path = out_dir / "station_review.parquet"
            ct_path = out_dir / "city_review.csv"
            th_path = out_dir / "thresholds.json"
            self.assertTrue(st_path.is_file())
            self.assertTrue(ct_path.is_file())
            self.assertTrue(th_path.is_file())

            st = pd.read_parquet(st_path)
            ct = pd.read_csv(ct_path)
            th = json.loads(th_path.read_text(encoding="utf-8"))

            self.assertEqual(list(st.columns), STATION_REVIEW_COLUMNS)
            self.assertEqual(list(ct.columns), CITY_REVIEW_COLUMNS)

            expected_ver = compute_data_version(in_path)
            self.assertTrue((st["data_version"] == expected_ver).all())
            self.assertTrue((ct["data_version"] == expected_ver).all())
            self.assertEqual(th["data_version"], expected_ver)
            self.assertEqual(th["z_threshold"], 3.5)
            self.assertEqual(th["scale_floor"], 0.013)
            self.assertEqual(th["reference_mode"], "DIRECT_REF")

            # Component metric TR_AADT must be excluded
            self.assertFalse((st["metric_type"] == "TR_AADT").any())

            def get_row(city: str, lid: str, yr: int) -> pd.Series:
                sub = st[(st["city"] == city) & (st["location_id"] == lid) & (st["year"] == yr)]
                self.assertEqual(len(sub), 1, f"Expected 1 row for {(city, lid, yr)}")
                return sub.iloc[0]

            # MAD == 0 protection: +5% shift (A02, 2024) must NOT trigger lech_nam_truoc
            r_a02_24 = get_row("CityA", "A02", 2024)
            self.assertNotIn("lech_nam_truoc", r_a02_24["signals"])
            self.assertEqual(r_a02_24["muc_tin_cay"], "tin_cay")

            # A01 spikes 2x in 2023 and returns/shifts in 2024 -> lech_nam_truoc in both 2023 & 2024
            r_a01_23 = get_row("CityA", "A01", 2023)
            r_a01_24 = get_row("CityA", "A01", 2024)
            r_a01_25 = get_row("CityA", "A01", 2025)
            self.assertIn("lech_nam_truoc", r_a01_23["signals"])
            self.assertEqual(r_a01_23["muc_tin_cay"], "dung_duoc_co_ghi_chu")
            # Causal window: in 2023 only 1 lech_nam_truoc so far -> False; in 2024 & 2025 (>=2 in last 3y) -> True
            self.assertFalse(bool(r_a01_23["can_kiem_tra"]))
            self.assertTrue(bool(r_a01_24["can_kiem_tra"]))
            self.assertTrue(bool(r_a01_25["can_kiem_tra"]))

            # All remaining signals
            self.assertIn("doi_vi_tri", get_row("CityA", "A03", 2024)["signals"])
            self.assertIn("khong_do_truc_tiep", get_row("CityA", "A04", 2024)["signals"])
            self.assertEqual(get_row("CityA", "A05", 2024)["muc_tin_cay"], "khong_nen_dung")
            self.assertIn("nhieu_vi_tri", get_row("CityA", "A05", 2024)["signals"])
            self.assertEqual(get_row("CityA", "A06", 2024)["muc_tin_cay"], "khong_nen_dung")
            self.assertIn("gia_tri_bat_thuong", get_row("CityA", "A06", 2024)["signals"])
            self.assertIn("xuat_hien_bien_mat", get_row("CityA", "A07", 2022)["signals"])

            # Multi-direction collapses to 1 row and keeps worst |z| direction ("out")
            r_adir_24 = get_row("CityA", "A_DIR", 2024)
            self.assertIn("lech_nam_truoc", r_adir_24["signals"])
            self.assertGreater(float(r_adir_24["yoy_robust_z"]), 3.5)

            # Consecutive thieu_do_phu triggers can_kiem_tra (B01 2023+2024); isolated (B02 2022, 2024) does not
            r_b01_23 = get_row("CityB", "B01", 2023)
            r_b01_24 = get_row("CityB", "B01", 2024)
            r_b02_24 = get_row("CityB", "B02", 2024)
            self.assertEqual(r_b01_24["muc_tin_cay"], "khong_nen_dung")
            self.assertFalse(bool(r_b01_23["can_kiem_tra"]))
            self.assertTrue(bool(r_b01_24["can_kiem_tra"]))
            self.assertFalse(bool(r_b02_24["can_kiem_tra"]))

            # Single-year unknown coverage & modelled -> chua_du_thong_tin
            self.assertEqual(get_row("CityC", "C01", 2023)["muc_tin_cay"], "chua_du_thong_tin")
            r_d01 = get_row("CityD", "D01", 2023)
            self.assertEqual(r_d01["muc_tin_cay"], "chua_du_thong_tin")
            self.assertIn("khong_do_truc_tiep", r_d01["signals"])

            # ly_do never empty
            self.assertTrue(st["ly_do"].fillna("").str.len().gt(0).all())

    def test_without_2025_and_deterministic_repeat(self) -> None:
        df = _make_synthetic_dataset(max_year=2024)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            in_path = tmp_dir / "traffic_2024.parquet"
            out1 = tmp_dir / "out1"
            out2 = tmp_dir / "out2"
            df.to_parquet(in_path, index=False)

            self.assertEqual(main(["--input", str(in_path), "--output", str(out1)]), EXIT_OK)
            self.assertEqual(main(["--input", str(in_path), "--output", str(out2)]), EXIT_OK)

            st1 = pd.read_parquet(out1 / "station_review.parquet")
            st2 = pd.read_parquet(out2 / "station_review.parquet")
            assert_frame_equal(st1, st2)
            self.assertEqual(int(st1["year"].max()), 2024)

    def test_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            out_dir = tmp_dir / "out"

            # Missing file -> EXIT_ERROR (1)
            self.assertEqual(
                main(["--input", str(tmp_dir / "missing.parquet"), "--output", str(out_dir)]),
                EXIT_ERROR,
            )

            # Missing required column -> EXIT_ERROR (1)
            bad_df = pd.DataFrame({"city": ["Zurich"], "year": [2024]})
            bad_path = tmp_dir / "bad.parquet"
            bad_df.to_parquet(bad_path, index=False)
            self.assertEqual(main(["--input", str(bad_path), "--output", str(out_dir)]), EXIT_ERROR)

            # Empty parquet with valid schema -> EXIT_SKIP (10)
            empty_df = _make_synthetic_dataset(max_year=2024).iloc[0:0].copy()
            empty_path = tmp_dir / "empty.parquet"
            empty_df.to_parquet(empty_path, index=False)
            self.assertEqual(main(["--input", str(empty_path), "--output", str(out_dir)]), EXIT_SKIP)

    def test_cli_subprocess(self) -> None:
        df = _make_synthetic_dataset(max_year=2024)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            in_path = tmp_dir / "traffic.parquet"
            out_dir = tmp_dir / "out"
            df.to_parquet(in_path, index=False)

            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "assets.station_review",
                    "--input",
                    str(in_path),
                    "--output",
                    str(out_dir),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, EXIT_OK, msg=proc.stderr)
            self.assertTrue((out_dir / "station_review.parquet").is_file())


if __name__ == "__main__":
    unittest.main()
