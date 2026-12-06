import copy
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from fake_crawl.catalog import Catalog, RELEASES
from traffic_crawl.common import canonical, fingerprint, safe_path, write_bytes, write_json
from traffic_crawl.crawler import Client, acquire_lock, crawl_records
from traffic_crawl.parser import parse_raw
from fake_crawl.server import ReplayServer


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.datasets = self.root / 'datasets'
        feature = dict(type='Feature', id='001', geometry=dict(type='Point', coordinates=[16.4,48.2]),
                       properties=dict(station_id='001', year=2025, AADT=123.25, AAWT=None,
                                       osmid='1234567890123456789', raw_oneway=None,
                                       osm_oneway=False, osm_n_candidates=2))
        self.features = [feature, copy.deepcopy(feature), dict(copy.deepcopy(feature), id='002')]
        self.path = 'Austria/Vienna/treated/Vienna_AADT_AAWT_2025.geojson'
        self.collection = dict(type='FeatureCollection', name='Vienna', crs=dict(type='name', properties=dict(name='urn:ogc:def:crs:OGC:1.3:CRS84')), features=self.features)
        write_json(self.datasets / self.path, self.collection)
        previous = copy.deepcopy(self.collection)
        for f in previous['features']:
            f['properties']['year'] = 2024
        write_json(self.datasets / self.path.replace('2025', '2024'), previous)
        self.server = ReplayServer(('127.0.0.1',0), Catalog(self.datasets, RELEASES/'release_0.json'), page_size=2)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def release(self, number=1, fault=None):
        self.server.catalog = Catalog(self.datasets, RELEASES/f'release_{number}.json', fault)

    def client(self, name, retries=4):
        return Client(self.base,self.root/'raw'/name,retries=retries,delay=0)

    def test_publication_blocks_direct_access(self):
        key = fingerprint(self.path)[:24]
        self.assertEqual(self.client('zero').json('/api/sources?min_year=2025')['sources'], [])
        for endpoint in [f'/items/{key}/0', f'/records?source={key}', f'/files/{key}', '/raw']:
            with self.assertRaises(HTTPError) as context:
                urlopen(self.base + endpoint)
            self.assertEqual(context.exception.code,404)
        report = crawl_records(self.client('initial'))
        self.assertTrue(report['passed'])
        self.assertTrue(report['no_new_data'])
        self.release()
        self.assertEqual(len(self.client('catalog').json('/api/sources?min_year=2025')['sources']),1)

    def test_incremental_offline_portable_types_and_no_http_parse(self):
        self.release()
        report = crawl_records(self.client('first'),workers=2)
        self.assertTrue(report['passed'])
        self.assertEqual(report['new_records'],3)
        self.assertFalse(list((self.root/'raw/first').rglob('*.geojson')))
        archived = self.root/'portable'/'run'
        shutil.copytree(self.root/'raw/first', archived)
        with patch('urllib.request.urlopen',side_effect=AssertionError('Offline parse attempted HTTP')):
            parsed = parse_raw(archived,self.root/'stage/datasets',self.root/'raw/.crawl-state')
        self.assertTrue(parsed['passed'])
        actual = json.loads((self.root/'stage/datasets'/self.path).read_text(encoding='utf-8'))
        self.assertEqual(actual,self.collection)
        self.assertIs(type(actual['features'][0]['properties']['year']),int)
        self.assertIs(actual['features'][0]['properties']['osm_oneway'],False)
        self.assertIsNone(actual['features'][0]['properties']['raw_oneway'])
        self.assertEqual(actual['features'][0]['properties']['osmid'],'1234567890123456789')
        self.assertEqual(len(actual['features']),3)  # identical observations retained
        second = crawl_records(self.client('second'))
        self.assertTrue(second['no_new_data'])
        self.assertEqual(second['fetched'],0)
        self.assertEqual(second['metrics']['requests'],1)  # discovery only, no detail/page requests

    def test_partial_resume_and_transient_faults(self):
        self.release()
        self.server.chaos=True
        partial = crawl_records(self.client('partial'),max_records=1,workers=1)
        self.assertFalse(partial['passed'])
        self.assertGreater(partial['metrics']['retries'],0)
        full = crawl_records(self.client('recovered'),workers=2)
        self.assertTrue(full['passed'])
        self.assertEqual(full['resumed'],1)
        self.assertEqual(full['fetched'],2)
        self.assertGreater(full['duplicate_links'],0)

    def test_retry_exhaustion_does_not_advance_checkpoint(self):
        self.release()
        self.server.chaos=True
        failed = crawl_records(self.client('failed',retries=0),workers=1)
        self.assertFalse(failed['passed'])
        recovered = crawl_records(self.client('retry'),workers=1)
        self.assertTrue(recovered['passed'])
        self.assertFalse(recovered['no_new_data'])

    def test_changed_revision_is_fetched(self):
        self.release()
        self.assertTrue(crawl_records(self.client('first'))['passed'])
        data=copy.deepcopy(self.collection)
        data['features'][0]['properties']['AADT']=999
        write_json(self.datasets/self.path,data)
        self.release()
        changed=crawl_records(self.client('changed'))
        self.assertTrue(changed['passed'])
        self.assertEqual(changed['fetched'],3)

    def test_completed_archive_cannot_be_overwritten_by_another_fetch(self):
        self.release()
        client=self.client('completed')
        self.assertTrue(crawl_records(client)['passed'])
        before=(client.output/'sources.json').read_bytes()
        with self.assertRaisesRegex(ValueError,'already complete'):
            crawl_records(client)
        self.assertEqual((client.output/'sources.json').read_bytes(),before)

    def test_fetch_without_parse_is_redelivered_from_cache(self):
        self.release()
        first=crawl_records(self.client('downloaded'))
        self.assertTrue(first['passed'])
        pending=crawl_records(self.client('pending'))
        self.assertFalse(pending['no_new_data'])
        self.assertEqual(pending['fetched'],0)
        self.assertEqual(pending['resumed'],3)
        self.assertEqual(pending['pending_parse'],[self.path])
        self.assertTrue(parse_raw(self.root/'raw/pending',self.root/'stage/datasets')['passed'])
        self.assertTrue(crawl_records(self.client('after-parse'))['no_new_data'])

    def test_restored_archive_acknowledges_stage_checkpoint_without_custom_flags(self):
        self.release()
        stage=self.root/'minio-stage'
        raw=stage/'raw/downloaded'
        self.assertTrue(crawl_records(Client(self.base,raw,delay=0))['passed'])
        restored=self.root/'minio-download/run'
        shutil.copytree(raw,restored)
        self.assertTrue(parse_raw(restored,stage/'datasets')['passed'])
        repeated=crawl_records(Client(self.base,stage/'raw/next',delay=0))
        self.assertTrue(repeated['no_new_data'])

    def test_parse_failure_rolls_back_files_and_does_not_consume_revision(self):
        write_json(self.datasets/'Austria/Vienna/treated/Vienna_AADT_2025.geojson',self.collection)
        self.release()
        crawl_records(self.client('two-sources'))
        targets=[self.root/'stage/datasets'/e['path'] for e in self.server.catalog.source_manifest(min_year=2025)]
        for target in targets:write_json(target,{'previous':'valid'})
        replace=Path.replace
        def fail_second(path,destination):
            if path.name=='1.geojson' and Path(destination)==targets[1]:
                raise OSError('Simulated full disk during publication')
            return replace(path,destination)
        with patch.object(Path,'replace',fail_second):
            report=parse_raw(self.root/'raw/two-sources',self.root/'stage/datasets')
        self.assertFalse(report['passed'])
        for target in targets:self.assertEqual(json.loads(target.read_text()),{'previous':'valid'})
        retry=crawl_records(self.client('after-parse-error'))
        self.assertFalse(retry['no_new_data'])
        self.assertEqual(retry['fetched'],0)
        self.assertEqual(retry['resumed'],6)

    def test_inconsistent_source_cache_is_refreshed_on_retry(self):
        self.release()
        crawl_records(self.client('cached'))
        cache=next((self.root/'raw/.crawl-state/cache').iterdir())
        poisoned=copy.deepcopy(self.features[0]);poisoned['properties']['AADT']=999
        write_json(cache/'payloads/0.json',poisoned)
        write_bytes(cache/'html/0.html',('<script id="record-data" type="application/json">'+canonical(poisoned)+'</script>').encode())
        failed=crawl_records(self.client('bad-cache'))
        self.assertFalse(failed['passed'])
        self.assertTrue((cache/'refresh.required').exists())
        fixed=crawl_records(self.client('fixed-cache'))
        self.assertTrue(fixed['passed'])
        self.assertEqual(fixed['fetched'],3)
        self.assertFalse((cache/'refresh.required').exists())

    def test_multi_source_failure_keeps_checkpoint_transactional(self):
        other=copy.deepcopy(self.collection)
        write_json(self.datasets/'Austria/Vienna/treated/Vienna_AADT_2025.geojson',other)
        self.release()
        actual_fetch=Client.fetch
        failures={'enabled':True}
        sources=self.server.catalog.source_manifest(min_year=2025)
        second_id=sources[-1]['id']
        def fail_second(client,path):
            if failures['enabled'] and f'/items/{second_id}/' in path:
                raise OSError('Simulated second source outage')
            return actual_fetch(client,path)
        with patch.object(Client,'fetch',fail_second):
            failed=crawl_records(self.client('multi-failed'),workers=1)
        self.assertFalse(failed['passed'])
        self.assertEqual(failed['new_sources'],1)
        recovered=crawl_records(self.client('multi-recovered'),workers=1)
        self.assertTrue(recovered['passed'])
        self.assertEqual(recovered['new_sources'],2)
        self.assertEqual(recovered['new_records'],6)
        self.assertGreaterEqual(recovered['resumed'],3)

    def test_force_fetch_cannot_mutate_an_earlier_raw_snapshot(self):
        self.release()
        crawl_records(self.client('first'))
        before={p.relative_to(self.root/'raw/first').as_posix():p.read_bytes()
                for p in (self.root/'raw/first').rglob('*.html')}
        self.server.catalog.release['label']='Changed publication page label'
        self.assertTrue(crawl_records(self.client('forced'),force=True)['passed'])
        for relative,content in before.items():
            self.assertEqual((self.root/'raw/first'/relative).read_bytes(),content)
        self.assertTrue(parse_raw(self.root/'raw/first',self.root/'old-stage/datasets')['passed'])

    def test_corrupt_raw_rejected_without_overwriting_stage(self):
        self.release()
        crawl_records(self.client('first'))
        stage=self.root/'stage/datasets'
        original=stage/self.path
        write_json(original,dict(keep='previous valid data'))
        payload=next((self.root/'raw/first').rglob('payloads/0.json'))
        write_json(payload,dict(type='Feature',properties=dict(AADT=-999)))
        report=parse_raw(self.root/'raw/first',stage)
        self.assertFalse(report['passed'])
        self.assertEqual(json.loads(original.read_text()),dict(keep='previous valid data'))

    def test_fault_profiles_do_not_mutate_source_and_are_not_repaired(self):
        for fault in ('negative-aadt','missing-column'):
            with self.subTest(fault=fault):
                self.release(fault=fault)
                report=crawl_records(self.client(fault))
                self.assertTrue(report['passed'])
                target=self.root/fault/'datasets'
                parsed=parse_raw(self.root/'raw'/fault,target)
                self.assertTrue(parsed['passed'])
                actual=json.loads((target/self.path).read_text(encoding='utf-8'))
                props=actual['features'][0]['properties']
                if fault=='negative-aadt': self.assertEqual(props['AADT'],-1)
                else: self.assertTrue(all('osmid' not in f['properties'] for f in actual['features']))
                self.assertEqual(json.loads((self.datasets/self.path).read_text()),self.collection)
                with urlopen(self.base) as response:
                    self.assertIn(b'FAULT INJECTION',response.read())

    def test_traversal_origin_and_lock_guards(self):
        for relative in ('../file','/absolute','C:/file','a/../../file','a\\b','file:ads'):
            with self.assertRaises(ValueError):safe_path(self.root,relative)
        with self.assertRaises(ValueError):self.client('urls').url('https://outside.example/file')
        # A crawler that is running holds the OS lock; a second crawl on the same state is refused.
        state=self.root/'state';state.mkdir();held=acquire_lock(state/'crawler.lock')
        try:
            with self.assertRaises(ValueError):crawl_records(self.client('locked'),state_dir=state)
        finally:held.close()

    def test_cli_contract_in_subprocess(self):
        self.release()
        output=self.root/'raw/cli'
        command=[sys.executable,'-m','fake_crawl','crawl','--base-url',self.base,'--output',str(output),'--delay','0']
        result=subprocess.run(command,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        offline=subprocess.run([sys.executable,'-m','fake_crawl','parse','--input',str(output),'--output',str(self.root/'cli-stage/datasets')],capture_output=True,text=True)
        self.assertEqual(offline.returncode,0,offline.stderr)

    def test_release_configs_cumulative(self):
        configs=[json.loads((RELEASES/f'release_{i}.json').read_text()) for i in range(4)]
        self.assertEqual(configs[0]['max_year'],{})
        self.assertEqual(set(configs[1]['max_year']),{'Vienna','Zurich','Hamburg','Oslo'})
        self.assertEqual(set(configs[2]['max_year'])-set(configs[1]['max_year']),{'London','Madrid'})
        self.assertEqual(len(configs[3]['max_year']),23)
        for a,b in zip(configs,configs[1:]):self.assertTrue(set(a['max_year'])<=set(b['max_year']))


if __name__=='__main__':unittest.main()
