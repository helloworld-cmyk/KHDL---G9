import argparse
import json
import logging
import math
import os
from pathlib import Path

from .catalog import Catalog, RELEASES
from .crawler import Client, crawl_records
from .parser import ack_raw, parse_raw
from .server import ReplayServer

ROOT = Path(__file__).resolve().parents[1]


def positive(value):
    value = int(value)
    if value < 1:
        raise argparse.ArgumentTypeError('Must be >= 1')
    return value


def nonnegative(value):
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError('Must be finite and >= 0')
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description='Traffic data publication, incremental crawl and offline parse')
    parser.add_argument('--verbose', action='store_true')
    commands = parser.add_subparsers(dest='command', required=True)
    serve = commands.add_parser('serve')
    serve.add_argument('--datasets', type=Path, default=ROOT / 'datasets')
    serve.add_argument('--release-file', type=Path, default=Path(os.getenv('RELEASE_FILE', RELEASES / 'release_0.json')))
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8765)
    serve.add_argument('--page-size', type=positive, default=100)
    serve.add_argument('--chaos', action='store_true', help='Retry demo: 429 then 503 and duplicate links')
    serve.add_argument('--delay', type=nonnegative, default=0)
    serve.add_argument('--fault', choices=('negative-aadt', 'missing-column'), help='Corrupt served 2025 data only; never modify datasets')
    fetch = commands.add_parser('crawl')
    fetch.add_argument('--base-url', default=os.getenv('MOCK_WEB_URL', 'http://127.0.0.1:8765'))
    fetch.add_argument('--output', type=Path, required=True, help='Per-run raw directory, e.g. runs/current/raw/<run_id>')
    fetch.add_argument('--state-dir', type=Path, help='Shared resume state; default <output-parent>/.crawl-state')
    fetch.add_argument('--origin', help='Stable source name across local and Docker URLs')
    fetch.add_argument('--city')
    fetch.add_argument('--min-year', type=int, default=2025, help='Default incremental scenario: newly published 2025 files only')
    fetch.add_argument('--all-years', action='store_true', help='Include baseline years, useful for fidelity tests')
    fetch.add_argument('--retries', type=int, choices=range(21), default=4)
    fetch.add_argument('--timeout', type=positive, default=15)
    fetch.add_argument('--delay', type=nonnegative, default=0.01)
    fetch.add_argument('--workers', type=positive, default=4)
    fetch.add_argument('--max-records', type=positive, help='Stop early to test recovery; incomplete fetch returns 1')
    fetch.add_argument('--force', action='store_true', help='Fetch known revisions again for a deliberate rerun')
    fetch.add_argument('--treated-output', type=Path, help='Optional convenience: parse after successful fetch; default fetch only')
    offline = commands.add_parser('parse')
    offline.add_argument('--input', type=Path, required=True)
    offline.add_argument('--output', type=Path, required=True, help='<stage>/datasets; GeoJSON paths remain Country/City/treated/...')
    offline.add_argument('--state-dir',type=Path,help='Optional shared receipt state for a restored archive or custom crawler state-dir')
    offline.add_argument('--no-ack', action='store_true', help='Defer acknowledgement until publish succeeds')
    ack = commands.add_parser('ack', help='Acknowledge a run only after successful publication')
    ack.add_argument('--input', type=Path, required=True)
    ack.add_argument('--state-dir', type=Path, required=True)
    ack.add_argument('--source', help='Acknowledge only this source ID')
    demo = commands.add_parser('demo')
    demo.add_argument('--datasets', type=Path, default=ROOT / 'datasets')
    demo.add_argument('--output', type=Path, default=ROOT / 'tmp' / 'fake_crawl-demo')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format='%(levelname)s %(message)s')
    try:
        if args.command == 'serve':
            catalog = Catalog(args.datasets, args.release_file, args.fault)
            server = ReplayServer((args.host, args.port), catalog, args.page_size, args.chaos, args.delay)
            print(f'MOCK WEB http://{args.host}:{server.server_port} release={catalog.release["release"]} fault={args.fault}', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
            return 0
        if args.command == 'ack':
            report = ack_raw(args.input, args.state_dir, args.source)
        elif args.command == 'parse':
            report = parse_raw(args.input, args.output,args.state_dir, no_ack=args.no_ack)
        elif args.command == 'demo':
            from .demo import run_demo
            report = run_demo(args.datasets, args.output)
        else:
            if args.workers > 32:
                parser.error('workers must be <= 32')
            client = Client(args.base_url, args.output, args.retries, args.timeout, args.delay)
            report = crawl_records(client, args.city, None if args.all_years else args.min_year,
                                   args.state_dir, args.workers, args.max_records, args.force, origin=args.origin)
            if report['passed'] and args.treated_output:
                report['parse'] = parse_raw(args.output, args.treated_output,args.state_dir)
                report['passed'] = report['passed'] and report['parse']['passed']
        print(json.dumps(report, ensure_ascii=True, indent=2))
        if report.get('no_new_data'):
            print('no_new_data: no new source revisions; downstream steps should be not_run')
        return 0 if report['passed'] else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    except KeyboardInterrupt:
        print('Interrupted. Rerun the same command to resume cached records.')
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
