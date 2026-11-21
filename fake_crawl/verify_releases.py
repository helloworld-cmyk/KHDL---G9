"""Real-data acceptance: 35-city baseline + 3 incremental HTTP publications.

No build/train/backend steps: those belong to the other group members.
"""
import argparse
import csv
import json
import shutil
import threading
import time
from pathlib import Path

from .catalog import Catalog, FILE_PATTERN, RELEASES
from traffic_crawl.common import fingerprint, now, write_json
from traffic_crawl.crawler import Client, crawl_records
from traffic_crawl.parser import parse_raw
from .server import ReplayServer


def verify(datasets, output, counts=None, quality=False, state_dir=None, port=0):
    root = Path(datasets).resolve()
    output = Path(output).resolve()
    if output.exists():
        raise ValueError('Use a fresh verification output directory')
    stage = output / 'datasets'
    stage.mkdir(parents=True)
    reference = {}
    for path in sorted(root.glob('*/*/treated/*.geojson')):
        relative = path.relative_to(root)
        year = int(FILE_PATTERN.match(path.name)[1])
        reference[relative.as_posix()] = path
        if year <= 2024:
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    server = ReplayServer(('127.0.0.1', port), Catalog(root, RELEASES / 'release_0.json'))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}'
    results = []
    try:
        initial = crawl_records(Client(url, output / 'raw' / 'release-0', delay=0), workers=8, state_dir=state_dir)
        assert initial['passed'] and initial['no_new_data']
        for release, expected_rows in [(1,1081),(2,7100),(3,11729)]:
            server.catalog = Catalog(root, RELEASES / f'release_{release}.json')
            raw = output / 'raw' / f'release-{release}'
            started = time.monotonic()
            print(f'RELEASE {release}: fetch starts, expected {expected_rows} rows',flush=True)
            fetched = crawl_records(Client(url, raw, delay=0), workers=8, state_dir=state_dir)
            assert fetched['passed'], fetched['failures']
            assert fetched['new_records'] == expected_rows, fetched['new_records']
            parsed = parse_raw(raw,stage,state_dir)
            assert parsed['passed'], parsed['failures']
            repeated = crawl_records(Client(url, output/'raw'/f'repeat-{release}',delay=0),workers=8, state_dir=state_dir)
            assert repeated['no_new_data'] and repeated['fetched']==0
            result=dict(release=release,new_rows=fetched['new_records'],new_files=fetched['new_sources'],
                        parsed_files=len(parsed['files']),repeat_no_new_data=True,seconds=round(time.monotonic()-started,2))
            results.append(result)
            print(json.dumps(result),flush=True)
        # The mock is now offline; parse restored archives without HTTP/checkpoints.
        server.shutdown()
        thread.join(timeout=5)
        restored = output/'restored'/'release-1'
        shutil.copytree(output/'raw/release-1',restored)
        offline = parse_raw(restored,output/'offline/datasets')
        assert offline['passed']
        return finalize(root,output,counts,quality,state_dir)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def finalize(datasets,output,counts=None,quality=False,state_dir=None):
    """Validate existing completed runs without re-fetching (also useful after a checker fix)."""
    from datetime import datetime
    root,output=Path(datasets).resolve(),Path(output).resolve()
    stage=output/'datasets'
    results=[]
    for number,expected_rows in [(1,1081),(2,7100),(3,11729)]:
        raw=output/'raw'/f'release-{number}'
        fetched=json.loads((raw/'crawl_report.json').read_text(encoding='utf-8'))
        repeated=json.loads((output/'raw'/f'repeat-{number}'/'crawl_report.json').read_text(encoding='utf-8'))
        assert fetched['passed'] and fetched['new_records']==expected_rows
        assert repeated['no_new_data'] and repeated['fetched']==0
        assert parse_raw(raw,stage,state_dir)['passed']
        elapsed=(datetime.fromisoformat(fetched['finished_at'].replace('Z','+00:00'))-
                 datetime.fromisoformat(fetched['started_at'].replace('Z','+00:00'))).total_seconds()
        results.append(dict(release=number,new_rows=expected_rows,new_files=fetched['new_sources'],
                            http_fetched=fetched['fetched'],cache_resumed=fetched['resumed'],
                            repeat_no_new_data=True,fetch_seconds=round(elapsed,2)))
    restored=output/'restored/release-1'
    if not restored.exists():
        shutil.copytree(output/'raw/release-1',restored)
    assert parse_raw(restored,output/'offline/datasets')['passed']
    actual_counts={}
    reference=list(root.glob('*/*/treated/*.geojson'))
    assert len(list(stage.glob('*/*/treated/*.geojson')))==len(reference)
    for source in reference:
        relative=source.relative_to(root)
        original=json.loads(source.read_text(encoding='utf-8-sig'))
        actual=json.loads((stage/relative).read_text(encoding='utf-8'))
        assert fingerprint(original)==fingerprint(actual),str(relative)
        actual_counts[(relative.parts[1],int(FILE_PATTERN.match(relative.name)[1]))]=len(actual['features'])
    quality_errors=[]
    if quality:
        from assets.check_treated import check_city
        for city in sorted(set(c for c,_ in actual_counts)):
            for path,problems in check_city(city,root=output).items():
                if problems:quality_errors.append(dict(path=str(path),problems=problems))
        assert not quality_errors,quality_errors
    merged_rows=None
    dropped=[]
    if counts:
        if not quality:
            raise ValueError('Layer-1 counts are AFTER merge; use --quality in the GIS environment')
        from assets.merge_treated import merge
        merged,dropped_frame,missing=merge(root=output)
        assert not missing,missing
        grouped=merged.groupby(['city','year']).size()
        merged_counts={(str(city),int(year)):int(value) for (city,year),value in grouped.items()}
        with Path(counts).open(encoding='utf-8-sig',newline='') as stream:
            expected={(row['city'],int(row['year'])):int(row['rows']) for row in csv.DictReader(stream)}
        assert merged_counts==expected,'Post-merge city/year counts differ from the reference'
        merged_rows=len(merged)
        dropped=dropped_frame[['city','year','station_id','reason']].to_dict(orient='records')
        dropped_frame.to_csv(output/'merge_dropped.csv',index=False,encoding='utf-8')
    report=dict(passed=True,verified_at=now(),releases=results,cities=len(set(c for c,_ in actual_counts)),
                files=len(reference),treated_rows=sum(actual_counts.values()),merged_rows=merged_rows,
                merge_dropped=dropped,offline_parse=True,reference_counts_checked=bool(counts),
                quality_checked=quality,quality_errors=quality_errors)
    write_json(output/'acceptance_report.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datasets',default='datasets')
    parser.add_argument('--output',required=True)
    parser.add_argument('--counts')
    parser.add_argument('--quality',action='store_true',help='Requires the project GIS environment; crawler itself stays stdlib-only')
    parser.add_argument('--state-dir',help='Optional dedicated acceptance cache')
    parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--finish',action='store_true',help='Recheck completed archives/stage without fetching again')
    args=parser.parse_args()
    if args.finish:
        report=finalize(args.datasets,args.output,args.counts,args.quality,args.state_dir)
    else:
        report=verify(args.datasets,args.output,args.counts,args.quality,args.state_dir,args.port)
    print(json.dumps(report,indent=2))
