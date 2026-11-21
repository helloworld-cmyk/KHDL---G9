"""Opt-in integration with the group's real GeoJSON checker (not needed in CI)."""
import importlib.util
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from fake_crawl.catalog import Catalog, RELEASES
from traffic_crawl.crawler import Client, crawl_records
from traffic_crawl.parser import parse_raw
from fake_crawl.server import ReplayServer

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.getenv('FAKE_CRAWL_REAL_DATA') == '1' and importlib.util.find_spec('geopandas'),
                     'Set FAKE_CRAWL_REAL_DATA=1 in the project GIS environment')
class RealDataTests(unittest.TestCase):
    def test_vienna_fidelity_and_quality_gate_faults(self):
        from assets.check_treated import check_city
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            server = ReplayServer(('127.0.0.1', 0), Catalog(ROOT/'datasets', RELEASES/'release_1.json'))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                for name,fault in [('normal',None),('negative','negative-aadt'),('missing','missing-column')]:
                    with self.subTest(profile=name):
                        server.catalog = Catalog(ROOT/'datasets', RELEASES/'release_1.json',fault)
                        raw = root/'raw'/name
                        fetched = crawl_records(Client(base,raw,delay=0),city='Vienna',workers=4)
                        self.assertTrue(fetched['passed'])
                        stage = root/name
                        self.assertTrue(parse_raw(raw,stage/'datasets')['passed'])
                        problems = [p for issues in check_city('Vienna',root=stage).values() for p in issues]
                        if fault is None:
                            self.assertEqual(problems,[])
                            for path in (stage/'datasets/Austria/Vienna/treated').glob('*.geojson'):
                                original = ROOT/'datasets/Austria/Vienna/treated'/path.name
                                self.assertEqual(json.loads(path.read_text(encoding='utf-8')),json.loads(original.read_text(encoding='utf-8')))
                        elif fault == 'negative-aadt':
                            self.assertTrue(any('flow outside' in p for p in problems),problems)
                        else:
                            self.assertTrue(any('missing columns' in p and 'osmid' in p for p in problems),problems)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
