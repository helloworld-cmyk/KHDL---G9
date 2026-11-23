import contextlib
import html
import io
import json
import sqlite3
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from traffic_crawl.__main__ import main
from traffic_crawl.common import fingerprint


def make_source(city, year, records):
    header = dict(type='FeatureCollection', name=f'{city}_AADT_{year}')
    features = [dict(type='Feature', properties=dict(AADT=100 + i, osmid=str(i)),
                     geometry=dict(type='Point', coordinates=[16.0 + i / 100, 48.0]))
                for i in range(records)]
    source = dict(id=f'{city.lower()}-{year}', country='Austria', city=city, year=year,
                  path=f'Austria/{city}/treated/{city}_AADT_{year}.geojson', records=records, header=header)
    source['revision'] = fingerprint(dict(header, features=features))
    return source, features


SOURCES = [make_source('Vienna', 2024, 3), make_source('Vienna', 2025, 2)]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, content_type='text/html; charset=utf-8'):
        data = body.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        by_id = {s['id']: (s, f) for s, f in SOURCES}
        if parts.path == '/api/sources':
            listed = [s for s, _ in SOURCES if s['year'] >= int(query.get('min_year', ['0'])[0])]
            self.reply(json.dumps(dict(release=1, sources=listed)), 'application/json')
        elif parts.path == '/records':
            source, _ = by_id[query['source'][0]]
            links = ''.join(f'<a data-record="true" href="/items/{source["id"]}/{i}">{i}</a>'
                            for i in range(source['records']))
            self.reply(f'<html>{links}</html>')
        elif parts.path.startswith('/items/'):
            _, _, key, index = parts.path.split('/')
            payload = html.escape(json.dumps(by_id[key][1][int(index)]), quote=False)
            self.reply(f'<html><script id="record-data" type="application/json">{payload}</script></html>')
        else:
            self.send_error(404)


def run(*argv):
    with contextlib.redirect_stdout(io.StringIO()):
        return main(list(argv))


class OriginAckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        port = cls.server.server_address[1]
        cls.urls = (f'http://127.0.0.1:{port}', f'http://localhost:{port}')

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / 'crawl'

    def tearDown(self):
        self.tmp.cleanup()

    def crawl(self, run_id, url, *extra):
        raw = self.root / 'raw' / run_id
        code = run('crawl', '--base-url', url, '--output', str(raw), '--state-dir', str(self.state),
                   '--all-years', '--delay', '0', *extra)
        self.assertEqual(code, 0)
        return raw, json.loads((raw / 'crawl_report.json').read_text(encoding='utf-8'))

    def parse(self, raw, run_id, *extra):
        out = self.root / 'workspace' / run_id / 'datasets'
        self.assertEqual(run('parse', '--input', str(raw), '--output', str(out),
                             '--state-dir', str(self.state), *extra), 0)
        return out

    def receipts(self):
        db = sqlite3.connect(self.state / 'checkpoint.sqlite')
        try:
            return dict(db.execute('SELECT id, parsed_at FROM sources').fetchall())
        finally:
            db.close()

    def test_origin_survives_url_change(self):
        raw, report = self.crawl('r1', self.urls[0], '--origin', 'mock-web')
        self.assertEqual(report['origin'], 'mock-web')
        self.assertEqual(json.loads((raw / 'sources.json').read_text(encoding='utf-8'))['origin'], 'mock-web')
        self.parse(raw, 'r1')
        _, again = self.crawl('r2', self.urls[1], '--origin', 'mock-web')
        self.assertTrue(again['no_new_data'])
        self.assertEqual(again['metrics']['requests'], 1)

    def test_default_origin_is_base_url(self):
        raw, report = self.crawl('r1', self.urls[0])
        self.assertEqual(report['origin'], self.urls[0] + '/')
        self.parse(raw, 'r1')
        _, same = self.crawl('r2', self.urls[0])
        self.assertTrue(same['no_new_data'])
        _, other = self.crawl('r3', self.urls[1])
        self.assertFalse(other['no_new_data'])
        self.assertEqual(other['new_sources'], len(SOURCES))

    def test_no_ack_then_ack(self):
        raw, _ = self.crawl('r1', self.urls[0], '--origin', 'mock-web')
        out = self.parse(raw, 'r1', '--no-ack')
        self.assertEqual(len(list(out.rglob('*.geojson'))), len(SOURCES))
        self.assertTrue(all(v is None for v in self.receipts().values()))
        _, pending = self.crawl('r2', self.urls[0], '--origin', 'mock-web')
        self.assertFalse(pending['no_new_data'])
        self.assertEqual(pending['fetched'], 0)
        self.assertEqual(run('ack', '--input', str(raw), '--state-dir', str(self.state)), 0)
        self.assertTrue(all(self.receipts().values()))
        _, done = self.crawl('r3', self.urls[0], '--origin', 'mock-web')
        self.assertTrue(done['no_new_data'])

    def test_ack_single_source(self):
        raw, _ = self.crawl('r1', self.urls[0], '--origin', 'mock-web')
        target = SOURCES[1][0]['id']
        self.assertEqual(run('ack', '--input', str(raw), '--state-dir', str(self.state), '--source', target), 0)
        receipts = self.receipts()
        self.assertTrue(receipts[target])
        self.assertIsNone(receipts[SOURCES[0][0]['id']])
        self.assertEqual(run('ack', '--input', str(raw), '--state-dir', str(self.state), '--source', 'missing'), 1)


if __name__ == '__main__':
    unittest.main()
