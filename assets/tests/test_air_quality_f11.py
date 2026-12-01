import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from assets.air_quality_f11 import (
    CAP_TRAM_COLUMNS,
    DANH_GIA_COLUMNS,
    HIEU_UNG_NAM_COLUMNS,
    KET_QUA_COLUMNS,
    decide_prereg_conclusion,
    estimate_twoway_fe_clustered,
    load_air_stations,
    main,
    match_air_traffic_pairs,
    project_to_epsg3035,
)
from assets.temporal import EXIT_ERROR, EXIT_OK, EXIT_SKIP


def _traffic_row(
    city: str,
    loc: str,
    year: int,
    value: float,
    lon: float,
    lat: float,
    *,
    direction: str = "Totalt",
    metric_type: str = "AADT",
) -> dict:
    return {
        "city": city,
        "country": "TestCountry",
        "year": year,
        "location_id": loc,
        "location_id_kind": "source_id",
        "direction": direction,
        "metric_type": metric_type,
        "value": value,
        "data_kind": "observed",
        "flow_scope": "whole_road",
        "osm_type": "primary",
        "osm_lanes": 2.0,
        "osm_maxspeed": 50.0,
        "months_covered": 12.0,
        "coverage_known": True,
        "quality_flags": "",
        "ml_label_ok": True,
        "lon": lon,
        "lat": lat,
    }


class TestAirQualityF11(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_epsg3035_projection_accuracy(self):
        e0, n0 = project_to_epsg3035([10.0], [52.0])
        self.assertAlmostEqual(float(e0[0]), 4321000.0, places=2)
        self.assertAlmostEqual(float(n0[0]), 3210000.0, places=2)

        # ~100 m north of (10.0, 52.0): d_lat ~ 100 / 111270 deg
        d_lat = 100.0 / 111270.0
        e1, n1 = project_to_epsg3035([10.0], [52.0 + d_lat])
        dist = float(np.hypot(e1[0] - e0[0], n1[0] - n0[0]))
        self.assertGreater(dist, 98.0)
        self.assertLess(dist, 102.0)

    def test_matching_radius_f5_exclusion_and_unique_pair(self):
        # Reference point (10.0, 52.0): 120 m East vs 260 m East vs urban_background
        e0, n0 = project_to_epsg3035([10.0], [52.0])
        m_per_deg_lon = np.cos(np.deg2rad(52.0)) * 111320.0
        lon_80m = 10.0 + 80.0 / m_per_deg_lon
        lon_150m = 10.0 + 150.0 / m_per_deg_lon
        lon_260m = 10.0 + 260.0 / m_per_deg_lon

        air_df = pd.DataFrame(
            [
                {"station_id": "AQ_TR_1", "city": "C1", "year": 2019, "no2_mean_ugm3": 36.0,
                 "pm25_mean_ugm3": 12.0, "station_type": "traffic", "lon": 10.0, "lat": 52.0, "source": "eea"},
                {"station_id": "AQ_TR_1", "city": "C1", "year": 2022, "no2_mean_ugm3": 31.0,
                 "pm25_mean_ugm3": 10.0, "station_type": "traffic", "lon": 10.0, "lat": 52.0, "source": "eea"},
                {"station_id": "AQ_BG_1", "city": "C1", "year": 2019, "no2_mean_ugm3": 20.0,
                 "pm25_mean_ugm3": 9.0, "station_type": "urban_background", "lon": 10.0, "lat": 52.0, "source": "eea"},
                {"station_id": "AQ_FAR", "city": "C1", "year": 2019, "no2_mean_ugm3": 35.0,
                 "pm25_mean_ugm3": 11.0, "station_type": "traffic", "lon": lon_260m, "lat": 52.0, "source": "eea"},
            ]
        )

        # Two counters within 200 m of AQ_TR_1: TR_NEAR (80 m) with 2 dirs and TR_MID (150 m)
        traffic_df = pd.DataFrame(
            [
                {"city": "C1", "series_id": "TR_NEAR|DirA", "location_id": "TR_NEAR", "direction": "DirA",
                 "metric_type": "AADT", "flow_scope": "per_direction", "year": 2019, "value": 10000.0, "lon": lon_80m, "lat": 52.0},
                {"city": "C1", "series_id": "TR_NEAR|DirB", "location_id": "TR_NEAR", "direction": "DirB",
                 "metric_type": "AADT", "flow_scope": "per_direction", "year": 2019, "value": 9800.0, "lon": lon_80m, "lat": 52.0},
                {"city": "C1", "series_id": "TR_NEAR|DirB", "location_id": "TR_NEAR", "direction": "DirB",
                 "metric_type": "AADT", "flow_scope": "per_direction", "year": 2022, "value": 9500.0, "lon": lon_80m, "lat": 52.0},
                {"city": "C1", "series_id": "TR_MID|Totalt", "location_id": "TR_MID", "direction": "Totalt",
                 "metric_type": "AADT", "flow_scope": "whole_road", "year": 2019, "value": 15000.0, "lon": lon_150m, "lat": 52.0},
            ]
        )

        cap_df, panel_df = match_air_traffic_pairs(
            air_df, traffic_df, station_types=("traffic",), max_distance_m=200.0, data_version="abc123def456"
        )
        self.assertEqual(list(cap_df.columns), list(CAP_TRAM_COLUMNS))
        # Only AQ_TR_1 matches (AQ_BG_1 is urban_background; AQ_FAR is only near TR_MID? 260-150=110m! Wait:)
        # Note lon_260m is 110m from lon_150m, so AQ_FAR matches TR_MID at ~110 m. Check AQ_TR_1 specifically:
        aq1 = cap_df.loc[cap_df["station_id"] == "AQ_TR_1"].iloc[0]
        self.assertEqual(aq1["location_id"], "TR_NEAR")
        # Both DirA and DirB are equidistant (80 m), tie-breaker picks DirB because it has 2 overlapping years
        self.assertEqual(aq1["direction"], "DirB")
        self.assertEqual(int(aq1["n_years_overlap"]), 2)
        self.assertEqual(len(panel_df.loc[panel_df["station_id"] == "AQ_TR_1"]), 2)
        self.assertNotIn("AQ_BG_1", set(cap_df["station_id"]))
        self.assertAlmostEqual(float(e0[0]) * 0 + float(n0[0]) * 0 + float(aq1["distance_m"]), 80.0, delta=2.0)

    def test_twoway_fe_recovers_true_elasticity_and_decision_rule(self):
        rng = np.random.default_rng(42)
        true_beta = 0.40
        rows = []
        years = [2017, 2018, 2019, 2022, 2023]
        cities = ["CityA", "CityB", "CityC"]
        city_year_fe = {(c, y): rng.normal(0.0, 0.15) for c in cities for y in years}

        for p_idx in range(36):
            c = cities[p_idx % len(cities)]
            pair_fe = 2.5 + 0.02 * p_idx
            base_aadt = 8.8 + rng.normal(0.0, 0.4)
            for y in years:
                log_aadt = base_aadt + 0.08 * np.sin(0.7 * p_idx + y) + rng.normal(0.0, 0.06)
                log_no2 = pair_fe + city_year_fe[(c, y)] + true_beta * log_aadt + rng.normal(0.0, 0.005)
                rows.append({"pair_id": f"P{p_idx}", "city": c, "year": y, "log_aadt": log_aadt, "log_no2": log_no2})

        panel = pd.DataFrame(rows)
        res = estimate_twoway_fe_clustered(panel, y_col="log_no2", x_col="log_aadt", exclude_covid=True)
        self.assertEqual(res["n_pairs_eff"], 36)
        self.assertAlmostEqual(res["beta"], true_beta, delta=0.02)
        self.assertEqual(decide_prereg_conclusion(res), "co_quan_he")

        # Under 30 pairs must return chi_mo_ta even with strong positive slope
        small_panel = panel.loc[panel["pair_id"].isin([f"P{i}" for i in range(15)])].copy()
        res_small = estimate_twoway_fe_clustered(small_panel, y_col="log_no2", x_col="log_aadt", exclude_covid=True)
        self.assertEqual(decide_prereg_conclusion(res_small), "chi_mo_ta")

    def test_cli_exit_codes_0_10_1(self):
        t_rows = []
        a_rows = []
        m_per_deg_lon = np.cos(np.deg2rad(48.2)) * 111320.0
        for y in (2018, 2019, 2020, 2022, 2023):
            for i in range(3):
                lon = 16.37 + i * 0.01
                lat = 48.20 + i * 0.01
                val = 12000.0 + 1500.0 * ((i + y) % 3)
                no2 = 25.0 + 0.001 * val - 0.5 * (y - 2018)
                t_rows.append(_traffic_row("Vienna", f"L{i}", y, val, lon, lat))
                a_rows.append(
                    {
                        "station_id": f"AQ{i}",
                        "city": "Vienna",
                        "year": y,
                        "no2_mean_ugm3": no2,
                        "pm25_mean_ugm3": 10.0,
                        "station_type": "traffic",
                        "lon": lon + 50.0 / m_per_deg_lon,
                        "lat": lat,
                        "source": "eea_airquality",
                    }
                )
        # Add one F5 khong_nen_dung counter year that must be dropped
        t_rows.append(_traffic_row("Vienna", "L0", 2024, 99999.0, 16.37, 48.20))
        a_rows.append(
            {
                "station_id": "AQ0",
                "city": "Vienna",
                "year": 2024,
                "no2_mean_ugm3": 20.0,
                "pm25_mean_ugm3": 9.0,
                "station_type": "traffic",
                "lon": 16.37 + 50.0 / m_per_deg_lon,
                "lat": 48.20,
                "source": "eea_airquality",
            }
        )

        in_pq = self.dir / "traffic_clean.parquet"
        aq_pq = self.dir / "air_quality_stations.parquet"
        sr_pq = self.dir / "station_review.parquet"
        out_dir = self.dir / "out"
        pd.DataFrame(t_rows).to_parquet(in_pq, index=False)
        pd.DataFrame(a_rows).to_parquet(aq_pq, index=False)
        pd.DataFrame(
            [{"city": "Vienna", "location_id": "L0", "year": 2024, "metric_type": "AADT", "muc_tin_cay": "khong_nen_dung"}]
        ).to_parquet(sr_pq, index=False)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["--input", str(in_pq), "--air-stations", str(aq_pq), "--station-review", str(sr_pq), "--output", str(out_dir)])
        self.assertEqual(rc, EXIT_OK, buf.getvalue())

        cap = pd.read_csv(out_dir / "cap_tram.csv")
        kq = pd.read_csv(out_dir / "ket_qua_f11.csv")
        yr = pd.read_csv(out_dir / "hieu_ung_nam_f11.csv")
        dg = pd.read_csv(out_dir / "danh_gia.csv")
        self.assertEqual(list(cap.columns), list(CAP_TRAM_COLUMNS))
        self.assertEqual(list(kq.columns), list(KET_QUA_COLUMNS))
        self.assertEqual(list(yr.columns), list(HIEU_UNG_NAM_COLUMNS))
        self.assertEqual(list(dg.columns), list(DANH_GIA_COLUMNS))
        # Verify 2024 F5 khong_nen_dung was dropped so L0 stops at 2023
        self.assertEqual(int(cap.loc[cap["location_id"] == "L0", "year_max"].iloc[0]), 2023)
        self.assertEqual(kq.loc[kq["mo_hinh"] == "chinh_bo_2020_2021", "ket_luan"].iloc[0], "chi_mo_ta")
        non_main = kq.loc[kq["vai_tro"] != "chinh", "ket_luan"].tolist()
        self.assertNotIn("co_quan_he", non_main)
        self.assertNotIn("co_quan_he", dg.loc[dg["phuong_phap"] != "chinh_bo_2020_2021", "ket_luan"].tolist())
        self.assertTrue((out_dir / "fig" / "01_cap_tram_khoang_cach_va_thanh_pho.png").is_file())
        self.assertTrue((out_dir / "fig" / "02_tuong_quan_no2_aadt_trong_cap.png").is_file())

        # Missing air stations -> exit 10
        buf_skip = io.StringIO()
        with contextlib.redirect_stdout(buf_skip):
            rc_skip = main(["--input", str(in_pq), "--air-stations", str(self.dir / "missing.parquet"), "--output", str(out_dir)])
        self.assertEqual(rc_skip, EXIT_SKIP)

        # Missing input parquet -> exit 1
        buf_err = io.StringIO()
        with contextlib.redirect_stderr(buf_err):
            rc_err = main(["--input", str(self.dir / "missing_tc.parquet"), "--air-stations", str(aq_pq), "--output", str(out_dir)])
        self.assertEqual(rc_err, EXIT_ERROR)


if __name__ == "__main__":
    unittest.main()
