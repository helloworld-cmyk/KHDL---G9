import argparse
import json
import logging
import math
import os
from pathlib import Path

from .crawler import Client, crawl_records
from .parser import acknowledge, parse_raw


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
    parser = argparse.ArgumentParser(description='Incremental crawl and offline parse of published traffic GeoJSON')
    parser.add_argument('--verbose', action='store_true')
    commands = parser.add_subparsers(dest='command', required=True)
    fetch = commands.add_parser('crawl')
    fetch.add_argument('--base-url', default=os.getenv('CRAWL_BASE_URL', 'http://127.0.0.1:8765'))
    fetch.add_argument('--output', type=Path, required=True, help='Per-run raw directory, e.g. runs/current/raw/<run_id>')
    fetch.add_argument('--state-dir', type=Path, help='Shared resume state; default <output-parent>/.crawl-state')
    fetch.add_argument('--city')
    fetch.add_argument('--min-year', type=int, default=2025, help='Only sources from this year onward')
    fetch.add_argument('--all-years', action='store_true', help='Include all published years')
    fetch.add_argument('--retries', type=int, choices=range(21), default=4)
    fetch.add_argument('--timeout', type=positive, default=15)
    fetch.add_argument('--delay', type=nonnegative, default=0.01)
    fetch.add_argument('--workers', type=positive, default=4)
    fetch.add_argument('--max-records', type=positive, help='Stop early; incomplete fetch returns 1')
    fetch.add_argument('--force', action='store_true', help='Fetch known revisions again')
    fetch.add_argument('--treated-output', type=Path, help='Parse into this datasets dir after a successful fetch')
    fetch.add_argument('--origin', help='Stable name for state, cache and receipts; default is the base URL')
    offline = commands.add_parser('parse')
    offline.add_argument('--input', type=Path, required=True)
    offline.add_argument('--output', type=Path, required=True, help='<stage>/datasets; GeoJSON paths remain Country/City/treated/...')
    offline.add_argument('--state-dir', type=Path, help='Shared receipt state for a restored archive or custom crawler state-dir')
    offline.add_argument('--no-ack', action='store_true', help='Do not record receipts in crawler state')
    receipt = commands.add_parser('ack')
    receipt.add_argument('--input', type=Path, required=True, help='Raw run directory')
    receipt.add_argument('--state-dir', type=Path, required=True)
    receipt.add_argument('--source', help='Acknowledge only this source id')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format='%(levelname)s %(message)s')
    try:
        if args.command == 'parse':
            report = parse_raw(args.input, args.output, args.state_dir, ack=not args.no_ack)
        elif args.command == 'ack':
            report = acknowledge(args.input, args.state_dir, args.source)
        else:
            if args.workers > 32:
                parser.error('workers must be <= 32')
            client = Client(args.base_url, args.output, args.retries, args.timeout, args.delay)
            report = crawl_records(client, args.city, None if args.all_years else args.min_year,
                                   args.state_dir, args.workers, args.max_records, args.force, args.origin)
            if report['passed'] and args.treated_output:
                report['parse'] = parse_raw(args.output, args.treated_output, args.state_dir)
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
