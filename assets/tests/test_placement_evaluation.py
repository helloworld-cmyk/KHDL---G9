import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from assets import placement_evaluation as evaluation
from assets.placement_candidates import FEATURES


def city_data() -> evaluation.CityData:
    n = 75
    positions = np.arange(n)
    stations = pd.DataFrame({name: positions + 1.0 for name in FEATURES})
    stations = stations.assign(city='London', location_id=[f'L{i:02d}' for i in positions], year=2025,
                               tang='primary', osm_type='primary', direction='both', flow_scope='whole_road',
                               lon=positions / 100, lat=51.0, osm_oneway_implied=False,
                               aadt=1000 + positions * 20, trusted=True, candidate_edge=True)
    km = pd.Series({'primary': 100.0})
    return evaluation.CityData(stations, np.column_stack((positions * 2500, np.zeros(n))), positions,
                               km, km.reindex(evaluation.TIERS, fill_value=0), {'city': 'London'})


class PlacementEvaluationTests(unittest.TestCase):
    def test_four_methods_score_full_k_without_reading_held_out_labels_to_choose(self):
        city = city_data()
        split = evaluation.Split(np.arange(20), np.arange(20, 55), np.arange(55, 75))
        expected = evaluation.pick_sites(city, split, pd.Series(dtype=float), 42)
        city.stations.loc[20:, 'aadt'] *= 100
        actual = evaluation.pick_sites(city, split, pd.Series(dtype=float), 42)
        for method in evaluation.METHODS:
            np.testing.assert_array_equal(actual[method], expected[method])
            self.assertEqual(len(set(actual[method])), 25)
            self.assertTrue(set(actual[method]) <= set(split.pool))
        with threadpool_limits(limits=1):
            results = pd.DataFrame(evaluation.score_split(city, split, 42, pd.Series(dtype=float)))
        self.assertEqual(len(results), 8)
        self.assertTrue(results.gia_tri.notna().all())

    def test_same_count_uses_the_actual_f2_size_and_keeps_its_sites(self):
        city = city_data()
        city.points[:, 0] /= 4
        split = evaluation.Split(np.arange(20), np.arange(20, 55), np.arange(55, 75))
        pooled = pd.Series(dtype=float)
        baseline = evaluation.pick_sites(city, split, pooled, 43)
        choices = evaluation.pick_sites(city, split, pooled, 43, same_count=True)
        count = len(choices['f2'])
        self.assertGreater(count, 0)
        self.assertLess(count, evaluation.K)
        np.testing.assert_array_equal(choices['f2'], baseline['f2'])
        for method in evaluation.METHODS:
            self.assertEqual(len(set(choices[method])), count)
            self.assertTrue(set(choices[method]) <= set(split.pool))
        expected_random = np.random.default_rng(np.random.SeedSequence([43, 1])).choice(
            split.pool, count, replace=False,
        )
        np.testing.assert_array_equal(choices['ngau_nhien'], expected_random)
        for method in ('duong_lon_truoc', 'trai_deu_dia_ly'):
            np.testing.assert_array_equal(choices[method], baseline[method][:count])
        with threadpool_limits(limits=1):
            rows = pd.DataFrame(evaluation.score_split(city, split, 43, pooled, same_count=True))
        self.assertEqual(len(rows), 8)
        self.assertTrue(rows.k.eq(count).all())
        self.assertTrue(rows.gia_tri.notna().all())

    def test_conclusion_requires_all_paired_seeds(self):
        rows = [dict(city=city, seed=seed, phuong_phap=method, thuoc_do=evaluation.PRIMARY, gia_tri=value)
                for city in evaluation.CITIES for seed in evaluation.SEEDS
                for method, value in [('f2', 0.1), ('ngau_nhien', 0.2)]]
        runs = pd.DataFrame(rows)
        _, summary = evaluation.summarize(runs, 'demo')
        self.assertEqual(summary.set_index('city').at['chung', 'ket_luan'], 'dat')
        runs.loc[0, 'gia_tri'] = np.nan
        _, summary = evaluation.summarize(runs, 'demo')
        overall = summary.set_index('city').loc['chung']
        self.assertEqual(overall.so_luot_hop_le, 9)
        self.assertEqual(overall.ket_luan, 'chua_du_du_lieu')

    def test_cli_missing_network_returns_skip(self):
        with tempfile.TemporaryDirectory() as workspace:
            root = Path(workspace)
            for source in ('input', 'road-lengths', 'station-context'):
                (root / source).touch()
            args = [item for flag in ('input', 'network', 'road-lengths', 'station-context', 'output')
                    for item in ('--' + flag, str(root / flag))]
            self.assertEqual(evaluation.main(args), 10)
            self.assertFalse((root / 'output').exists())


if __name__ == '__main__':
    unittest.main()
