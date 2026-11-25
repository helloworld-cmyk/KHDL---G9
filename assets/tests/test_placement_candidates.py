import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import LineString

from assets import placement_candidates as f2
from assets.context_features import TO_WGS84


class PlacementCandidateTests(unittest.TestCase):
    def test_road_density_clips_lines_at_the_ring(self):
        lines = np.array([
            LineString([(0, 0), (100, 0)]),
            LineString([(900, 0), (1100, 0)]),
            LineString([(900, 900), (950, 950)]),
        ], dtype=object)
        density = f2.road_density(np.array([[0, 0], [5000, 5000]]), lines)
        np.testing.assert_allclose(density, [0.2 / np.pi, 0])

    def test_cqr_uses_only_matching_edges_and_valid_intervals(self):
        edges = pd.DataFrame({'edge_id': list('abcdex'), 'osm_type': ['primary'] * 6})
        with tempfile.TemporaryDirectory() as directory:
            parquet = Path(directory) / 'f1.parquet'
            pd.DataFrame({
                'edge_id': list('abcde'),
                'osm_type': ['primary', 'secondary', 'primary', 'primary', 'primary'],
                'q10': [10, 10, 30, 10, np.nan], 'q90': [30, 40, 20, 30, 30],
                'trong_pham_vi': [True, True, True, False, True],
                'data_version': ['version'] * 5, 'model_version': ['model'] * 5,
            }).to_parquet(parquet, index=False)
            width, stats = f2.interval_width(edges, parquet, 'version')
            np.testing.assert_allclose(width, [20, np.nan, np.nan, np.nan, np.nan, np.nan], equal_nan=True)
            self.assertEqual(stats['candidate_cqr'], 1)
            self.assertEqual(stats['candidate_f1_type_mismatch'], 1)
            self.assertEqual(stats['candidate_without_f1_key'], 1)
            with self.assertRaisesRegex(ValueError, 'data_version'):
                f2.interval_width(edges, parquet, 'other_version')

    def test_ranked_selection_respects_all_tiers_and_shared_spacing(self):
        ranked = pd.DataFrame({'tang': ['primary', 'residential', 'primary', 'residential', 'residential']})
        coords = np.array([[0, 0], [1900, 0], [2400, 0], [2000, 0], [4100, 0]])
        self.assertEqual(f2.select_sites(ranked, coords, {'primary': 1, 'residential': 2}), [0, 3, 4])
        self.assertEqual(f2.select_sites(ranked, coords, {'primary': 1, 'residential': 3}), [0, 3, 4])

    def test_relocate_keeps_review_flags_and_assigns_only_nearby_unique_targets(self):
        x, y = 5_000_000, 2_800_000
        lon, lat = TO_WGS84.transform([x, x + 100, x + 200, x + 300, x + 5000, x + 9000], [y] * 6)
        stations = pd.DataFrame({
            'city': ['Vienna'] * 6, 'location_id': list('abcdef'), 'year': [2025] * 6,
            'tang': ['primary'] * 6, 'lon': lon, 'lat': lat,
            'muc_tin_cay': ['tin_cay'] * 4 + ['khong_nen_dung'] * 2,
            'can_kiem_tra': [False] * 4 + [True] * 2,
        })
        target_lon, target_lat = TO_WGS84.transform([x + 1300, x + 6500], [y, y])
        chosen = pd.DataFrame({'edge_id': ['first', 'second'], 'lon': target_lon, 'lat': target_lat})
        result = f2.relocate(stations, stations.iloc[:4], chosen, 'version').set_index('location_id')
        self.assertEqual(result.so_may_khac_cung_tang_1km.to_list(), [3, 3, 3, 3, 0, 0])
        self.assertEqual(result.edge_id_goi_y.dropna().to_dict(), {'d': 'first', 'e': 'second'})
        self.assertAlmostEqual(result.at['d', 'dist_goi_y_km'], 1.0, places=5)
        self.assertAlmostEqual(result.at['e', 'dist_goi_y_km'], 1.5, places=5)
        self.assertTrue(result.loc[list('abcf'), 'dist_goi_y_km'].isna().all())
        self.assertTrue(result.at['f', 'can_kiem_tra'])
        self.assertIn('2 km', result.at['f', 'ly_do'])
        self.assertIn('máy khác', result.at['a', 'ly_do'])

    def test_cli_missing_inputs_returns_skip_without_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'out'
            names = ('input', 'network', 'allocation', 'station-context', 'edge-context', 'station-review')
            args = [item for name in names for item in (f'--{name}', str(root / name))]
            self.assertEqual(f2.main([*args, '--output', str(output)]), 10)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
