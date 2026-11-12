import argparse
import json
import logging
import shutil
import tempfile
import threading
from pathlib import Path

from .catalog import Catalog
from .common import write_json
from .crawler import Client, crawl_records, download
from .server import ReplayServer

ROOT = Path(__file__).resolve().parents[1]


def nonnegative(value):
    number = float(value)
    if number < 0 or not __import__('math').isfinite(number):
        raise argparse.ArgumentTypeError('Must be a finite nonnegative number')
    return number


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('Must be >= 1')
    return number


def demo(args):
    """A bounded sample of real repository data; never downloads the entire dataset."""
    catalog = Catalog(args.datasets)
    sources = catalog.manifest(args.city, 'treated')
    if not sources:
        raise ValueError(f'No treated GeoJSON for {args.city}')
    source = sources[0]
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='traffic-replay-') as temporary:
        fixture = Path(temporary)
        sample = catalog.features(source['id'])[:args.sample]
        write_json(fixture / source['path'], dict(type='FeatureCollection', features=sample))
        raw = sorted(catalog.manifest(args.city, 'raw'), key=lambda e: e['size'])
        raw = next((e for e in raw if e['size'] <= 10 * 1024**2), None)
        if raw:
            destination = fixture / raw['path']
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(catalog.root / raw['path'], destination)
        write_json(output / 'demo_provenance.json', dict(simulated=True, sample=True,
                   source_path=source['path'], sample_records=len(sample), raw_file=raw,
                   note='First N existing treated features; raw file copied unchanged, at most 10 MiB.'))
        server = ReplayServer(('127.0.0.1', 0), Catalog(fixture), page_size=5, chaos=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            raw_report = download(Client(base, output / 'files', delay=0), kind='raw')
            first = crawl_records(Client(base, output / 'records', delay=0), max_records=3)
            second = crawl_records(Client(base, output / 'records', delay=0))
            third = crawl_records(Client(base, output / 'records', delay=0))
            result = dict(simulated=True, download_passed=raw_report['passed'],
                          partial_records=first['fetched'], recovery_passed=second['passed'],
                          recovered_records=second['fetched'], resume_skipped=third['skipped'],
                          resume_new_records=third['fetched'], resume_http_requests=third['metrics']['requests'],
                          duplicate_links=third['duplicate_links'],
                          quality_passed=third['quality_passed'], output=str(output))
            write_json(output / 'demo_report.json', result)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if raw_report['passed'] and second['passed'] and third['fetched'] == 0 else 1
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


def main():
    parser = argparse.ArgumentParser(description='Explicitly simulated traffic-data crawl pipeline (standard library only).')
    parser.add_argument('--verbose', action='store_true')
    sub = parser.add_subparsers(dest='command', required=True)
    serve = sub.add_parser('serve', help='Serve repository raw files and treated records over HTTP')
    serve.add_argument('--datasets', type=Path, default=ROOT / 'datasets')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8765)
    serve.add_argument('--page-size', type=positive_int, default=50)
    serve.add_argument('--chaos', action='store_true', help='First request: 429; second: 503; plus duplicate links')
    serve.add_argument('--delay', type=nonnegative, default=0)
    for command in ('download', 'crawl'):
        cmd = sub.add_parser(command)
        cmd.add_argument('--base-url', default='http://127.0.0.1:8765')
        cmd.add_argument('--city', help='City name or Country/City; omit for all available cities')
        cmd.add_argument('--output', type=Path, default=ROOT / 'fake_crawl' / 'output' / command)
        cmd.add_argument('--retries', type=int, choices=range(0, 21), default=4)
        cmd.add_argument('--timeout', type=positive_int, default=30)
        cmd.add_argument('--delay', type=nonnegative, default=0.05)
        if command == 'download':
            cmd.add_argument('--kind', choices=('raw', 'treated'), default='raw')
            cmd.add_argument('--max-files', type=positive_int)
            cmd.add_argument('--max-file-mb', type=nonnegative)
        else:
            cmd.add_argument('--max-records', type=positive_int, help='Limit NEW records; rerun without limit to finish')
    trial = sub.add_parser('demo', help='Bounded real-data sample, chaos, interruption and resume in one command')
    trial.add_argument('--datasets', type=Path, default=ROOT / 'datasets')
    trial.add_argument('--city', default='Vienna')
    trial.add_argument('--sample', type=positive_int, default=12)
    trial.add_argument('--output', type=Path, default=ROOT / 'fake_crawl' / 'output' / 'demo')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format='%(levelname)s %(message)s')
    try:
        if args.command == 'demo':
            return demo(args)
        if args.command == 'serve':
            server = ReplayServer((args.host, args.port), Catalog(args.datasets), args.page_size, args.chaos, args.delay)
            print(f'SIMULATED SOURCE: http://{args.host}:{server.server_port}', flush=True)
            print(f'Dataset: {args.datasets.resolve()} | chaos={args.chaos}', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
            return 0
        client = Client(args.base_url, args.output, args.retries, args.timeout, args.delay)
        if args.command == 'download':
            report = download(client, args.city, args.kind, args.max_files, args.max_file_mb)
            if not report['downloaded'] and not report['verified_existing']:
                raise ValueError('No files selected. Check city, kind, and limits.')
        else:
            report = crawl_records(client, args.city, args.max_records)
            if not report['sources']:
                raise ValueError('No treated sources selected. Check city.')
        print(json.dumps({k: v for k, v in report.items() if k not in ('sources', 'downloaded', 'verified_existing', 'excluded', 'artifacts')}, ensure_ascii=False, indent=2))
        print(f'Output: {args.output.resolve()}')
        return 0 if report['passed'] else 1
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    except KeyboardInterrupt:
        print('Interrupted. Rerun the same command to resume.')
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
