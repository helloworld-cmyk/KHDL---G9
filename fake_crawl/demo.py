"""Real-data acceptance demo for publication, incremental crawl and offline parse."""
import json
import shutil
import threading
from pathlib import Path

from .catalog import Catalog, RELEASES
from traffic_crawl.common import fingerprint, write_json
from traffic_crawl.crawler import Client, crawl_records
from traffic_crawl.parser import parse_raw
from .server import ReplayServer


def run_demo(datasets, output):
    output = Path(output).resolve()
    # Use a fresh directory each time so the demo never overwrites an earlier archive.
    from datetime import datetime, timezone
    output = output / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output.mkdir(parents=True)
    server = ReplayServer(('127.0.0.1', 0), Catalog(datasets, RELEASES / 'release_0.json'))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}'
    stage = output / 'stage' / 'datasets'
    city_root = Path(datasets) / 'Austria' / 'Vienna'
    try:
        for path in (city_root / 'treated').glob('*.geojson'):
            if int(path.stem.rsplit('_', 1)[-1]) <= 2024:
                destination = stage / 'Austria' / 'Vienna' / 'treated' / path.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
        initial = crawl_records(Client(url, output / 'raw' / 'release-0', delay=0), city='Vienna')
        server.catalog = Catalog(datasets, RELEASES / 'release_1.json')
        fetched = crawl_records(Client(url, output / 'raw' / 'release-1', delay=0), city='Vienna')
        parsed = parse_raw(output / 'raw' / 'release-1', stage)
        repeat = crawl_records(Client(url, output / 'raw' / 'repeat', delay=0), city='Vienna')
        # Prove the raw archive is portable and parse has no dependence on checkpoint/HTTP.
        restored = output / 'restored-archive'
        shutil.copytree(output / 'raw' / 'release-1', restored)
        server.shutdown()
        thread.join(timeout=5)
        rebuilt = parse_raw(restored, output / 'offline' / 'datasets')
        equal = []
        for item in rebuilt['files']:
            actual = Path(item['path'])
            relative = actual.relative_to(output / 'offline' / 'datasets')
            original = json.loads((Path(datasets) / relative).read_text(encoding='utf-8-sig'))
            equal.append(fingerprint(original) == fingerprint(json.loads(actual.read_text(encoding='utf-8'))))
        report = dict(passed=initial['no_new_data'] and fetched['passed'] and parsed['passed']
                      and repeat['no_new_data'] and rebuilt['passed'] and bool(equal) and all(equal),
                      initial_no_new_data=initial['no_new_data'], new_records=fetched['new_records'],
                      files_parsed=len(parsed['files']), repeat_no_new_data=repeat['no_new_data'],
                      offline_restored_equal=all(equal), output=str(output))
        write_json(output / 'demo_report.json', report)
        return report
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
