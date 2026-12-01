"""Build station-level annual NO2 & PM2.5 table for F11 (LO-2.3, offline).

Reads the latest D6 snapshots (EEA Air Quality + DEFRA UK-AIR) under
``<external>`` and writes ``air_quality_stations.parquet`` with EPSG:4326
coordinates and ``data_version``.

Usage (from the repository root)::

    python -m context_crawl.air_stations \\
      --external data/external \\
      --output outputs/air_quality/air_quality_stations.parquet
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from traffic_crawl.common import canonical

from .common import FIRST_YEAR, LAST_YEAR, load_cities
from .snapshot import file_hashes, latest
from .sources import defra_airquality, eea_airquality

ROOT = Path(__file__).resolve().parent.parent
EXIT_OK = 0
EXIT_SKIP = 10
EXIT_ERROR = 1

OUTPUT_COLUMNS = (
    'station_id',
    'city',
    'year',
    'no2_mean_ugm3',
    'pm25_mean_ugm3',
    'station_type',
    'lon',
    'lat',
    'source',
    'data_version',
)


def build_air_quality_stations(
    external: Path,
    cities: pd.DataFrame,
) -> tuple[pd.DataFrame, str] | tuple[None, None]:
    """Assemble station-year NO2/PM2.5 table from offline D6 snapshots."""
    external = Path(external)
    frames: list[pd.DataFrame] = []
    used: list[list[str]] = []

    for mod in (eea_airquality, defra_airquality):
        snap = latest(external / mod.PATH)
        if snap is None:
            continue
        used.extend(
            [f'{mod.PATH}/{snap.name}/{rel}', sha]
            for rel, sha in file_hashes(snap).items()
        )
        part = mod.extract_stations(snap, cities)
        if not part.empty:
            frames.append(part)

    if not used:
        return None, None

    data_version = hashlib.sha256(canonical(sorted(used)).encode()).hexdigest()[:12]
    if not frames:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    combined = pd.concat(frames, ignore_index=True)
    combined['year'] = pd.to_numeric(combined['year'], errors='coerce')
    combined['mean_ugm3'] = pd.to_numeric(combined['mean_ugm3'], errors='coerce')
    combined['lon'] = pd.to_numeric(combined['lon'], errors='coerce')
    combined['lat'] = pd.to_numeric(combined['lat'], errors='coerce')
    combined = combined[
        combined['year'].between(FIRST_YEAR, LAST_YEAR)
        & combined['mean_ugm3'].notna()
        & (combined['mean_ugm3'] > 0)
        & np.isfinite(combined['lon'])
        & np.isfinite(combined['lat'])
        & combined['lon'].between(-180.0, 180.0)
        & combined['lat'].between(-90.0, 90.0)
        & combined['station_type'].isin(['traffic', 'urban_background'])
    ].copy()
    if combined.empty:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    combined['year'] = combined['year'].astype(int)
    keys = ['station_id', 'city', 'year', 'station_type', 'lon', 'lat', 'source']
    no2 = (
        combined[combined['pollutant'] == 'NO2']
        .groupby(keys, as_index=False)['mean_ugm3']
        .mean()
        .rename(columns={'mean_ugm3': 'no2_mean_ugm3'})
    )
    if no2.empty:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    pm25 = (
        combined[combined['pollutant'] == 'PM2.5']
        .groupby(['station_id', 'city', 'year', 'source'], as_index=False)['mean_ugm3']
        .mean()
        .rename(columns={'mean_ugm3': 'pm25_mean_ugm3'})
    )
    # Left-join PM2.5 so F11 keeps every valid NO2 station even when PM2.5 is absent
    out = no2.merge(pm25, on=['station_id', 'city', 'year', 'source'], how='left')
    out['no2_mean_ugm3'] = out['no2_mean_ugm3'].round(2)
    out['pm25_mean_ugm3'] = out['pm25_mean_ugm3'].round(2)
    out['lon'] = out['lon'].round(6)
    out['lat'] = out['lat'].round(6)
    out['data_version'] = data_version
    out = (
        out[list(OUTPUT_COLUMNS)]
        .drop_duplicates(['station_id', 'city', 'year', 'source'], keep='first')
        .sort_values(['city', 'station_id', 'year'], kind='mergesort')
        .reset_index(drop=True)
    )
    return out, data_version


def run(
    external: Path,
    output: Path,
    cities_path: Path,
    codes_path: Path,
) -> tuple[int, str]:
    """Run offline station builder and write air_quality_stations.parquet."""
    if not Path(external).is_dir():
        return EXIT_SKIP, f'skipped: no external data directory {external}'

    cities = load_cities(cities_path, codes_path)
    out_df, data_version = build_air_quality_stations(Path(external), cities)
    if out_df is None:
        return EXIT_SKIP, f'skipped: no D6 snapshots under {external}'
    if out_df.empty:
        return EXIT_SKIP, 'skipped: no valid geo-located D6 NO2 station rows'

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_parquet(output, index=False)

    n_traffic = int(out_df.loc[out_df['station_type'] == 'traffic', 'station_id'].nunique())
    n_bg = int(out_df.loc[out_df['station_type'] == 'urban_background', 'station_id'].nunique())
    summary = {
        'output': str(output),
        'rows': int(len(out_df)),
        'cities': int(out_df['city'].nunique()),
        'stations': int(out_df['station_id'].nunique()),
        'traffic_stations': n_traffic,
        'urban_background_stations': n_bg,
        'pm25_rows': int(out_df['pm25_mean_ugm3'].notna().sum()),
        'data_version': data_version,
    }
    return EXIT_OK, json.dumps(summary, ensure_ascii=False, indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m context_crawl.air_stations',
        description='Build station-level annual NO2/PM2.5 Parquet from D6 snapshots.',
    )
    parser.add_argument('--external', required=True, type=Path, help='Root external snapshot directory.')
    parser.add_argument(
        '--output',
        required=True,
        type=Path,
        help='Destination Parquet path (air_quality_stations.parquet).',
    )
    parser.add_argument('--cities', type=Path, default=ROOT / 'assets' / 'cities_metadata.csv')
    parser.add_argument('--codes', type=Path, default=ROOT / 'assets' / 'city_region_codes.csv')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code, message = run(args.external, args.output, args.cities, args.codes)
    except Exception as exc:
        print(f'air_stations error: {exc}', file=sys.stderr)
        return EXIT_ERROR
    if code in (EXIT_OK, EXIT_SKIP):
        print(message)
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
