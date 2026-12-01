import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import LineString, box

from assets import context_features as d1


class StationContextTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.external = self.root / 'external'
        self.external.mkdir()
        self.traffic = self.root / 'traffic.parquet'
        self.output = self.root / 'output'
        self.x, self.y = 5_000_050, 2_800_050
        lon, lat = d1.TO_WGS84.transform(self.x, self.y)
        east_lon, east_lat = d1.TO_WGS84.transform(self.x + 2400, self.y)
        pd.DataFrame(
            [('Vienna', 'padded-001', 2023, east_lon, east_lat),
             ('Vienna', 'padded-001', 2024, lon, lat),
             ('Vienna', 'padded-001', 2025, np.nan, np.nan),
             ('Vienna', 'outside', 2025, east_lon, east_lat)],
            columns=['city', 'location_id', 'year', 'lon', 'lat'],
        ).to_parquet(self.traffic, index=False)

    def cli(self):
        return d1.main(['build', '--input', str(self.traffic), '--external', str(self.external),
                        '--output', str(self.output)])

    def test_offline_build_preserves_zero_and_unknown(self):
        region = box(self.x - 1500, self.y - 1500, self.x + 1500, self.y + 1500)
        grid = self.external / 'vienna.tif'
        raster = np.ones((31, 31), dtype='float32')
        raster[15, 22] = -200
        with rasterio.open(grid, 'w', driver='GTiff', crs='EPSG:3035', nodata=-200, count=1,
                           height=31, width=31, dtype='float32',
                           transform=from_origin(self.x - 1550, self.y + 1550, 100, 100)) as file:
            file.write(raster, 1)
        poi = self.external / 'vienna.parquet'
        pd.DataFrame({'osm_type': pd.Series(dtype='string'), 'osm_id': pd.Series(dtype='int64'),
                      'lon': pd.Series(dtype='float64'), 'lat': pd.Series(dtype='float64')}).to_parquet(poi)
        sources = [d1.make_source(self.external, path, dataset, 'Vienna', region)
                   for dataset, path in [('ghsl', grid), ('osm_poi', poi)]]
        d1.write_json(self.external / d1.MANIFEST, {'sources': sources})

        with patch('requests.sessions.Session.request', side_effect=AssertionError('offline build called HTTP')):
            self.assertEqual(self.cli(), 0)
        frame = pd.read_parquet(self.output / 'station_context.parquet')
        self.assertEqual(list(frame), d1.STATION_COLUMNS)
        self.assertEqual(frame['data_version'].unique().tolist(), [d1.sha256(self.traffic)[:12]])
        self.assertEqual(frame['pop_year'].unique().tolist(), [2020])
        self.assertEqual(str(frame['poi_500m'].dtype), 'Int64')
        stations = frame.set_index('location_id')
        self.assertGreater(stations.at['padded-001', 'pop_500m'], 0)
        self.assertTrue(pd.isna(stations.at['padded-001', 'pop_1km']))
        self.assertTrue(pd.isna(stations.at['padded-001', 'pop_density_1km']))
        self.assertEqual(stations.at['padded-001', 'poi_500m'], 0)
        self.assertTrue(pd.isna(stations.at['outside', 'pop_500m']))
        self.assertTrue(pd.isna(stations.at['outside', 'poi_500m']))
        report = json.loads((self.output / 'sources.json').read_text(encoding='utf-8'))
        self.assertEqual(report['totals'], {'stations': 2, 'ghsl_center_missing': 1, 'stations_missing_any': 2,
                                             'pop_500m_missing': 1, 'pop_1km_missing': 2,
                                             'poi_500m_missing': 1})

    def test_missing_sources_returns_skip_without_output(self):
        self.assertEqual(self.cli(), 10)
        self.assertFalse(self.output.exists())

    def test_edge_build_uses_half_length_and_preserves_unknown_values(self):
        network = self.root / 'network'
        network.mkdir()
        x, y = self.x, self.y
        n0 = gpd.GeoDataFrame(
            {'edge_id': ['a_b_0', 'c_d_0'], 'network_date': ['2026-11-23'] * 2},
            geometry=[LineString([(x - 500, y - 100), (x, y - 100), (x, y + 600)]),
                      LineString([(x + 2350, y), (x + 2450, y)])], crs=3035,
        )
        n0.to_crs(4326).to_parquet(network / 'vienna_edges.parquet', index=False)

        external = self.external / 'edge_context'
        external.mkdir()
        raster = external / 'vienna.tif'
        with rasterio.open(raster, 'w', driver='GTiff', crs='EPSG:3035', nodata=-200,
                           height=40, width=40, count=1, dtype='float32',
                           transform=from_origin(x - 2000, y + 2000, 100, 100)) as target:
            target.write(np.ones((40, 40), dtype='float32'), 1)
        lon, lat = d1.TO_WGS84.transform(x, y)
        poi = external / 'vienna.parquet'
        pd.DataFrame({'osm_type': ['node'], 'osm_id': [1], 'lon': [lon], 'lat': [lat]}).to_parquet(poi, index=False)
        region = box(x - 1500, y - 1500, x + 1500, y + 1500)
        sources = [d1.make_source(external, path, layer, 'Vienna', region)
                   for layer, path in [('ghsl', raster), ('osm_poi', poi)]]
        d1.write_json(external / d1.MANIFEST, {'sources': sources})
        args = ['build-edges', '--input', str(self.traffic), '--network', str(network),
                '--external', str(self.external), '--output', str(self.output), '--cities', 'Vienna']
        with patch('requests.sessions.Session.request', side_effect=AssertionError('offline build called HTTP')):
            self.assertEqual(d1.main(args), 0)
        root = self.output / 'edge_context'
        results = pd.read_parquet(root / 'vienna.parquet')
        self.assertEqual(list(results), d1.EDGE_COLUMNS)
        self.assertEqual(results.data_version.unique().tolist(), [d1.sha256(self.traffic)[:12]])
        results = results.set_index('edge_id')
        mid_x, mid_y = d1.TO_METRES.transform(results.at['a_b_0', 'lon'], results.at['a_b_0', 'lat'])
        self.assertAlmostEqual(mid_x, x, places=2)
        self.assertAlmostEqual(mid_y, y, places=2)
        self.assertEqual(results.at['a_b_0', 'poi_500m'], 1)
        self.assertGreater(results.at['a_b_0', 'pop_1km'], results.at['a_b_0', 'pop_500m'])
        self.assertAlmostEqual(results.at['a_b_0', 'pop_density_1km'], results.at['a_b_0', 'pop_1km'] / np.pi)
        self.assertTrue(pd.isna(results.at['c_d_0', 'poi_500m']))
        self.assertTrue(pd.isna(results.at['c_d_0', 'pop_1km']))
        report = json.loads((root / 'sources.json').read_text(encoding='utf-8'))
        self.assertEqual(report['totals']['edges_missing_any'], 1)
        self.assertEqual(report['by_city'][0]['network_sha256'], d1.sha256(network / 'vienna_edges.parquet'))
        self.assertFalse((self.output / 'sources.json').exists())

    def test_edge_build_missing_inputs_does_not_write_output(self):
        self.assertEqual(d1.main(['build-edges', '--input', str(self.traffic), '--network', str(self.root),
                                  '--external', str(self.external), '--output', str(self.output)]), 10)
        self.assertFalse(self.output.exists())

    def test_download_defaults_to_slice_and_replaces_other_providers(self):
        args = ['download', '--input', str(self.traffic), '--external', str(self.external)]
        with patch.object(d1, 'download_ghsl'), patch.object(d1, 'download_slices') as download_slice:
            self.assertEqual(d1.main(args), 0)
        download_slice.assert_called_once()

        stations, regions = d1.read_stations(self.traffic)
        poi = self.external / 'vienna.parquet'
        poi.write_bytes(b'cached POI')
        source = d1.make_source(self.external, poi, 'osm_poi', 'Vienna', regions['Vienna'], provider='BBBike')
        manifest = {'sources': [source]}
        self.assertEqual(list(d1.missing_crops(self.external, manifest, 'osm_poi', regions, stations,
                                              provider='SliceOSM')), ['Vienna'])
        source['provider'] = 'SliceOSM'
        self.assertEqual(d1.missing_crops(self.external, manifest, 'osm_poi', regions, stations,
                                          provider='SliceOSM'), {})

    def test_overpass_points_deduplicate_by_osm_type_and_id(self):
        lon, lat = d1.TO_WGS84.transform(self.x, self.y)
        center = {'lat': lat, 'lon': lon}
        node = {'type': 'node', 'id': 7, **center, 'tags': {'amenity': 'cafe', 'shop': 'bakery'}}
        way = {'type': 'way', 'id': 7, 'center': center, 'tags': {'office': 'company'}}
        records = d1.poi_frame([node, node, way], box(self.x - 10, self.y - 10, self.x + 10, self.y + 10))
        self.assertEqual(records[['osm_type', 'osm_id']].values.tolist(), [['node', 7], ['way', 7]])


if __name__ == '__main__':
    unittest.main()
