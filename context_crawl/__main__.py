import argparse
import hashlib
import json
import sys
from pathlib import Path

from .build import build_table, coverage, series_cities_from, write
from .common import load_cities
from .snapshot import fetch_source, latest
from .sources import SOURCES

ROOT = Path(__file__).resolve().parent.parent
SKIPPED = 10


def select(ids):
    if not ids:
        return SOURCES
    known = {s.ID: s for s in SOURCES}
    unknown = sorted(set(ids) - set(known))
    if unknown:
        raise ValueError(f'unknown source {unknown}; known: {sorted(known)}')
    return [known[i] for i in ids]


def file_fingerprint(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def run_fetch(args, sources):
    cities = load_cities(args.cities, args.codes)
    reports = []
    for source in sources:
        print(f'fetch {source.ID} ...', file=sys.stderr, flush=True)
        reports.append(fetch_source(args.external, source, cities))
    failed = [r for r in reports if r['status'] == 'failed']
    print(json.dumps({'sources': reports, 'failed': [r['id'] for r in failed]}, ensure_ascii=False, indent=2))
    # a failed source with an earlier snapshot keeps it; only a source with no snapshot at all fails the run
    return 1 if any(r['snapshot'] is None for r in failed) else 0


def run_build(args, sources):
    external = Path(args.external)
    if not external.is_dir():
        print(f'skipped: no external data directory {external}')
        return SKIPPED
    if all(latest(external / s.PATH) is None for s in sources):
        print(f'skipped: no context snapshot under {external}')
        return SKIPPED
    cities = load_cities(args.cities, args.codes)
    table, missing = build_table(external, sources, cities)
    if args.input:
        # quy ước 3: backend so data_version với fingerprint của traffic_clean đang phục vụ
        table['data_version'] = file_fingerprint(args.input)
    series = series_cities_from(args.series) if args.series else None
    coverage_path = write(table, coverage(table, series), args.output)
    print(json.dumps({'output': str(args.output), 'coverage': str(coverage_path), 'rows': len(table),
                      'data_version': table['data_version'].iloc[0], 'missing_sources': missing},
                     ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='context_crawl', description='City x year context data (7.6)')
    parser.add_argument('--cities', type=Path, default=ROOT / 'assets' / 'cities_metadata.csv')
    parser.add_argument('--codes', type=Path, default=ROOT / 'assets' / 'city_region_codes.csv')
    commands = parser.add_subparsers(dest='command', required=True)
    fetch = commands.add_parser('fetch', help='download a dated snapshot of each source (network)')
    fetch.add_argument('--external', type=Path, required=True)
    fetch.add_argument('--source', action='append', help='only this source id (repeatable)')
    build = commands.add_parser('build', help='write city_year_context.csv and do_phu.csv (offline)')
    build.add_argument('--external', type=Path, required=True)
    build.add_argument('--output', type=Path, required=True)
    build.add_argument('--input', type=Path,
                       help='traffic_clean.parquet; data_version = its fingerprint (default: hash of the snapshots)')
    build.add_argument('--series', type=Path, help='chi_so_thanh_pho_nam.csv: cities with a multi-year series (G1)')
    build.add_argument('--source', action='append', help='only this source id (repeatable)')
    args = parser.parse_args(argv)
    try:
        sources = select(args.source)
        return run_fetch(args, sources) if args.command == 'fetch' else run_build(args, sources)
    except (OSError, ValueError, KeyError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
