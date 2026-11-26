"""Self-contained offline tests for assets.city_traffic_index (LO-2.2).

Run from the repository root::

    python -m unittest discover -s assets/tests -v
"""

from __future__ import annotations

import contextlib
import io
import math
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from assets.city_traffic_index import OUTPUT_COLUMNS, build_city_traffic_index, main
from assets.temporal import EXIT_ERROR, EXIT_OK, EXIT_SKIP


def _row(city: str, loc_id: str, year: int, value: float, *, metric: str = 'AADT') -> dict:
    return {
        'city': city,
        'country': 'Austria' if city == 'Vienna' else 'Portugal',
        'year': year,
        'location_id': loc_id,
        'location_id_kind': 'source_id',
        'direction': 'both',
        'metric_type': metric,
        'value': value,
        'data_kind': 'observed',
        'flow_scope': 'two_way',
        'osm_type': 'primary',
        'osm_lanes': 2.0,
        'osm_maxspeed': 50.0,
        'months_covered': 12.0,
        'coverage_known': True,
        'quality_flags': '',
        'ml_label_ok': True,
        'lon': 16.37,
        'lat': 48.21,
    }


class CityTrafficIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_exact_fe_recovery_f5_exclusion_and_min_station_filter(self):
        # True log year effects relative to 2019 = 0.0: gamma = {2018: -0.05, 2019: 0.0, 2020: -0.25}
        gamma_true = {2018: -0.05, 2019: 0.0, 2020: -0.25}
        rows: list[dict] = []
        # 6 valid stations in Vienna with distinct station levels alpha_s;
        # station V05 is poisoned in 2020 (+200%) but marked khong_nen_dung by F5.
        for i in range(6):
            base = 4000.0 + i * 700.0
            for yr, g in gamma_true.items():
                val = base * math.exp(g)
                if i == 5 and yr == 2020:
                    val *= 3.0  # F5 outlier
                rows.append(_row('Vienna', f'V{i:02d}', yr, val))

        # Lisbon has only 3 stations (< MIN_STATIONS_PER_YEAR=5) -> excluded
        for i in range(3):
            for yr in (2019, 2020):
                rows.append(_row('Lisbon', f'L{i:02d}', yr, 3000.0))

        traffic_pq = self.dir / 'traffic_clean.parquet'
        pd.DataFrame(rows).to_parquet(traffic_pq, index=False)

        review_pq = self.dir / 'station_review.parquet'
        pd.DataFrame(
            [
                {
                    'city': 'Vienna',
                    'location_id': 'V05',
                    'year': 2020,
                    'metric_type': 'AADT',
                    'muc_tin_cay': 'khong_nen_dung',
                },
                {
                    'city': 'Vienna',
                    'location_id': 'V00',
                    'year': 2020,
                    'metric_type': 'AADT',
                    'muc_tin_cay': 'tot',
                },
            ]
        ).to_parquet(review_pq, index=False)

        out_df, version = build_city_traffic_index(traffic_pq, review_pq)
        self.assertEqual(len(version), 12)
        self.assertEqual(tuple(out_df.columns), OUTPUT_COLUMNS)
        self.assertEqual(out_df['city'].unique().tolist(), ['Vienna'])

        v = out_df.set_index('year')
        self.assertEqual(float(v.loc[2019, 'log_index']), 0.0)
        self.assertAlmostEqual(float(v.loc[2018, 'log_index']), -0.05, places=5)
        self.assertAlmostEqual(float(v.loc[2020, 'log_index']), -0.25, places=5)
        self.assertEqual(int(v.loc[2019, 'n_stations']), 6)
        self.assertEqual(int(v.loc[2020, 'n_stations']), 5)  # V05 dropped by F5

        # CLI run test
        out_csv = self.dir / 'chi_so.csv'
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['--input', str(traffic_pq), '--station-review', str(review_pq), '--output', str(out_csv)])
        self.assertEqual(rc, EXIT_OK, buf.getvalue())
        self.assertTrue(out_csv.is_file())

    def test_cli_exit_skip_and_error(self):
        # Empty parquet after filters -> EXIT_SKIP (10)
        tiny_pq = self.dir / 'tiny.parquet'
        pd.DataFrame([_row('Lisbon', 'L0', 2019, 1000.0)]).to_parquet(tiny_pq, index=False)
        out_csv = self.dir / 'out.csv'
        with contextlib.redirect_stdout(io.StringIO()):
            rc_skip = main(['--input', str(tiny_pq), '--output', str(out_csv)])
        self.assertEqual(rc_skip, EXIT_SKIP)
        self.assertFalse(out_csv.exists())

        # Missing input -> EXIT_ERROR (1)
        with contextlib.redirect_stderr(io.StringIO()):
            rc_err = main(['--input', str(self.dir / 'does_not_exist.parquet'), '--output', str(out_csv)])
        self.assertEqual(rc_err, EXIT_ERROR)


if __name__ == '__main__':
    unittest.main()
