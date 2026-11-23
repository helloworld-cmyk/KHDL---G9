import argparse
import json
import logging
import math
import os
import sys
from pathlib import Path

from .catalog import Catalog, RELEASES
from .server import ReplayServer

ROOT = Path(__file__).resolve().parents[1]
SHARED_COMMANDS = {'crawl': 'Fetch raw records', 'parse': 'Rebuild GeoJSON offline',
                   'ack': 'Acknowledge a published run'}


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
    argv = list(sys.argv[1:] if argv is None else argv)
    command = next((arg for arg in argv if arg != '--verbose'), None)
    if command in SHARED_COMMANDS:
        from traffic_crawl.__main__ import main as traffic_main

        # Keep the old mock web environment variable for compatibility.
        mock_url = os.getenv('MOCK_WEB_URL')
        if command == 'crawl' and mock_url and not any(
            arg == '--base-url' or arg.startswith('--base-url=') for arg in argv
        ):
            argv.extend(['--base-url', mock_url])
        return traffic_main(argv)

    parser = argparse.ArgumentParser(description='Mock publication of treated traffic GeoJSON')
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
    for name, help_text in SHARED_COMMANDS.items():
        commands.add_parser(name, help=f'{help_text} via traffic_crawl')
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
        from .demo import run_demo

        report = run_demo(args.datasets, args.output)
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return 0 if report['passed'] else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    except KeyboardInterrupt:
        print('Interrupted.')
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
