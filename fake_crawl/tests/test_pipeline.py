import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from fake_crawl.catalog import Catalog
from fake_crawl.common import digest, safe_path, write_json
from fake_crawl.crawler import Client, crawl_records, download, normalize
from fake_crawl.server import ReplayServer


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / 'datasets'
        self.raw = self.data / 'Test Country/Test City/raw/data.bin'
        self.raw.parent.mkdir(parents=True)
        self.raw.write_bytes(bytes(range(256)) * 100)
        # Identical content at two distinct source indices must NOT lose an observation.
        feature = dict(type='Feature', geometry=dict(type='Point', coordinates=[16.3, 48.2]), properties=dict(AADT='123', Street_id='001'))
        self.features = [feature, feature, dict(feature, properties=dict(AAWT=234))]
        write_json(self.data / 'Test Country/Test City/treated/City_AADT_2023.geojson', dict(type='FeatureCollection', features=self.features))
        self.catalog = Catalog(self.data)
        self.server = ReplayServer(('127.0.0.1', 0), self.catalog, page_size=2, chaos=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def client(self, name='crawl', retries=4):
        return Client(self.base, self.root / name, retries=retries, delay=0)

    def test_crawl_chaos_partial_resume_and_exact_content(self):
        first = crawl_records(self.client(), max_records=1)
        self.assertFalse(first['passed'])
        self.assertEqual(first['fetched'], 1)
        report = crawl_records(self.client())
        self.assertTrue(report['passed'])
        self.assertEqual(report['fetched'], 2)
        self.assertGreater(report['metrics']['retries'], 0)
        self.assertGreater(report['duplicate_links'], 0)
        again = crawl_records(self.client())
        self.assertEqual(again['fetched'], 0)
        self.assertEqual(again['skipped'], 3)
        output = next((self.root / 'crawl/normalized').rglob('*.geojson'))
        features = json.loads(output.read_text(encoding='utf-8'))['features']
        self.assertEqual(len(features), 3)
        self.assertEqual(features[0]['properties']['Street_id'], '001')
        self.assertEqual(features[0]['properties']['AADT'], 123)

    def test_download_range_resume_integrity_and_corrupt_existing(self):
        entry = self.catalog.manifest(kind='raw')[0]
        client = self.client('files')
        target = client.output / 'downloads' / entry['path']
        target.parent.mkdir(parents=True)
        partial = target.with_name(target.name + '.part')
        partial.write_bytes(self.raw.read_bytes()[:701])
        write_json(partial.with_name(partial.name + '.json'), dict(sha256=digest(self.raw)))
        report = download(client)
        self.assertTrue(report['passed'])
        self.assertEqual(target.read_bytes(), self.raw.read_bytes())
        events = [json.loads(line) for line in (client.output / 'requests.jsonl').read_text().splitlines()]
        self.assertTrue(any(e['status'] == 206 for e in events))
        self.assertEqual(len(download(self.client('files'))['verified_existing']), 1)
        target.write_bytes(b'corrupted')
        self.assertTrue(download(self.client('files'))['passed'])
        self.assertEqual(digest(target), digest(self.raw))

    def test_retry_exhaustion_then_recovery(self):
        report = download(self.client('files', retries=0))
        self.assertFalse(report['passed'])
        self.assertEqual(len(report['failed']), 1)
        self.assertTrue(download(self.client('files'))['passed'])

    def test_changed_source_invalidates_checkpoint(self):
        self.assertTrue(crawl_records(self.client())['passed'])
        key = next(iter(self.catalog.sources))
        self.catalog._features[key][2]['properties']['AAWT'] = 999
        report = crawl_records(self.client())
        self.assertTrue(report['passed'])
        self.assertEqual(report['fetched'], 3)
        self.assertEqual(report['skipped'], 0)

    def test_path_and_origin_guards(self):
        for relative in ('../secret', '/etc/passwd', 'C:/Windows/file', '..\\file', 'D:other'):
            with self.assertRaises(ValueError):
                safe_path(self.root, relative)
        with self.assertRaises(ValueError):
            self.client().url('https://outside.example/data')

    def test_quality_preserves_missing_and_rejects_invalid(self):
        cleaned, issues = normalize(dict(type='Feature', geometry=dict(type='Point', coordinates=[200, 90]), properties=dict(AADT=None, AAWT=True)))
        self.assertIsNone(cleaned['properties']['AADT'])
        self.assertIn('invalid AAWT', issues)
        self.assertIn('invalid WGS84 Point/LineString', issues)
        self.assertIn('missing valid AADT/AAWT', issues)

    def test_unknown_routes_and_manifest_city_filter(self):
        with self.assertRaises(HTTPError) as context:
            urlopen(self.base + '/files/not-a-real-id')
        self.assertEqual(context.exception.code, 404)
        self.assertEqual(len(self.client().json('/api/manifest?city=Test%20City')['files']), 2)
        self.assertEqual(self.client().json('/api/manifest?city=missing')['files'], [])


if __name__ == '__main__':
    unittest.main()
