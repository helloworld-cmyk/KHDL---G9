import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from context_crawl.snapshot import fetch_source, latest


def fake_source(content):
    state = {'content': content, 'fail': False}

    def fetch(dest, cities):
        if state['fail']:
            raise ConnectionError('offline')
        (dest / 'data.csv').write_text(state['content'], encoding='utf-8')

    source = SimpleNamespace(ID='test_src', PATH='fuel/test', NAME='Test', VERSION='v1', LICENSE='CC BY 4.0',
                             SOURCE_URL='https://example.org', fetch=fetch)
    return source, state


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.external = Path(self.tmp.name)
        manifest = {'sources': [{'id': 'd1_ghsl_vienna', 'dataset': 'ghsl', 'files': []}]}
        (self.external / 'MANIFEST.json').write_text(json.dumps(manifest), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self):
        return json.loads((self.external / 'MANIFEST.json').read_text(encoding='utf-8'))

    def test_second_fetch_without_change_writes_no_snapshot(self):
        source, _ = fake_source('a,b\n1,2\n')
        first = fetch_source(self.external, source, None, today='2026-11-24')
        second = fetch_source(self.external, source, None, today='2026-11-25')
        self.assertEqual(first['status'], 'new')
        self.assertEqual(second['status'], 'unchanged')
        self.assertEqual(second['snapshot'], '2026-11-24')
        dirs = [p.name for p in (self.external / 'fuel/test').iterdir()]
        self.assertEqual(dirs, ['2026-11-24'])
        entry = next(s for s in self.manifest()['sources'] if s['id'] == 'test_src')
        self.assertEqual(entry['downloaded_on'], '2026-11-24')
        self.assertEqual(entry['checked_on'], '2026-11-25')
        self.assertEqual(entry['license'], 'CC BY 4.0')
        self.assertEqual(entry['files'][0]['path'], 'fuel/test/2026-11-24/data.csv')
        self.assertEqual(len(entry['files'][0]['sha256']), 64)

    def test_changed_content_gets_new_snapshot(self):
        source, state = fake_source('a\n1\n')
        fetch_source(self.external, source, None, today='2026-11-24')
        state['content'] = 'a\n2\n'
        report = fetch_source(self.external, source, None, today='2026-11-25')
        self.assertEqual(report['status'], 'new')
        self.assertEqual(latest(self.external / 'fuel/test').name, '2026-11-25')

    def test_failure_keeps_previous_snapshot(self):
        source, state = fake_source('a\n1\n')
        fetch_source(self.external, source, None, today='2026-11-24')
        state['fail'] = True
        report = fetch_source(self.external, source, None, today='2026-11-25')
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['snapshot'], '2026-11-24')
        self.assertIn('offline', report['error'])
        self.assertEqual([p.name for p in (self.external / 'fuel/test').iterdir()], ['2026-11-24'])

    def test_other_manifest_entries_are_kept(self):
        source, _ = fake_source('x\n')
        fetch_source(self.external, source, None, today='2026-11-24')
        fetch_source(self.external, source, None, today='2026-11-24')
        ids = [s['id'] for s in self.manifest()['sources']]
        self.assertEqual(ids, ['d1_ghsl_vienna', 'test_src'])


if __name__ == '__main__':
    unittest.main()
