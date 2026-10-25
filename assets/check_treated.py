import argparse
import gzip
import re
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio

from .config import YEAR_START, YEAR_END
from .schema import (DATA_KINDS, DERIVATION_CLASSES, GEOMETRY_TYPES, PRIMARY, SCHEMA, cities,
                     city_metadata, file_label, kind)

ROOT = Path(__file__).resolve().parents[1]
FILE_PATTERN = re.compile(r'^(?P<city>.+?)_(?P<label>AADT_AAWT|AADT|AAWT)_(?P<year>\d{4})\.geojson$')
MIN_VALUE, MAX_VALUE = 2, 2e5
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _is_integer(values):
    return bool((values == np.round(values)).all())


# Problems of one column as read back by gpd.read_file
def column_problems(series, column_kind, ogr_subtype=None):
    present = series.dropna()
    if present.empty:
        return []
    dtype = series.dtype
    if column_kind == 'string':
        if dtype != object or not present.map(lambda v: isinstance(v, str)).all():
            return [f'expected strings, read {dtype}']
    elif column_kind == 'int':
        if series.isna().any() or not pd.api.types.is_integer_dtype(dtype):
            return [f'expected integers without missing values, read {dtype}']
    elif column_kind == 'float':
        if not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_bool_dtype(dtype):
            return [f'expected numbers, read {dtype}']
    elif column_kind == 'count':
        if not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_bool_dtype(dtype) \
                or (present < 0).any() or not _is_integer(present):
            return [f'expected non-negative integers, read {dtype}']
    elif column_kind == 'bool':
        # read_file returns float 1.0/0.0/NaN for a boolean field with nulls
        if ogr_subtype is not None and ogr_subtype != 'OFSTBoolean':
            return [f'expected a boolean field, file has {ogr_subtype}']
        if not (pd.api.types.is_bool_dtype(dtype) or set(present.unique()) <= {0, 1}):
            return [f'expected booleans, read {dtype}']
    elif column_kind == 'date':
        if not (pd.api.types.is_datetime64_any_dtype(dtype)
                or present.map(lambda v: isinstance(v, str) and bool(DATE.match(v))).all()):
            return [f'expected YYYY-MM-DD dates, read {dtype}']
    return []


def _read(path):
    path = Path(path)
    if path.suffix == '.gz':
        with gzip.open(path) as stream:
            data = stream.read()
        return gpd.read_file(data), pyogrio.read_info(data)
    return gpd.read_file(path), pyogrio.read_info(path)


# Problems of a layer 1 frame read back from a file
def frame_problems(gdf, info, *, merged=False, geometry_type=None, year=None, label=None):
    problems = []
    if gdf.crs is None or not gdf.crs.equals('EPSG:4326'):
        problems.append(f'CRS is {gdf.crs}, expected EPSG:4326')
    if gdf.empty:
        return problems + ['no features']

    columns = [c for c in gdf.columns if c != gdf.geometry.name]
    required = [c for c in SCHEMA if c not in PRIMARY] + (['city', 'country'] if merged else [])
    missing = [c for c in required if c not in columns]
    if missing:
        problems.append('missing columns: ' + ', '.join(missing))
    unknown = [c for c in columns if kind(c, merged=merged) is None]
    if unknown:
        problems.append('columns outside the schema: ' + ', '.join(unknown))
    if not any(c in columns for c in PRIMARY):
        problems.append('no AADT or AAWT column')
    elif label is not None and file_label(gdf) != label:
        problems.append(f'file name says {label}, columns give {file_label(gdf)}')

    subtypes = dict(zip(info['fields'], info['ogr_subtypes']))
    for column in columns:
        column_kind = kind(column, merged=merged)
        if column_kind is None:
            continue
        for problem in column_problems(gdf[column], column_kind, subtypes.get(column)):
            problems.append(f'{column}: {problem}')

    geometry = gdf.geometry
    if geometry.isna().any() or geometry.is_empty.any():
        problems.append('missing or empty geometries')
    # Invalid source geometries are dropped, with their reason, when the files are merged
    if merged and not geometry.is_valid.all():
        problems.append(f'{int((~geometry.is_valid).sum())} invalid geometries')
    if geometry.has_z.any():
        problems.append('geometries have Z coordinates')
    if geometry_type is not None:
        found = set(geometry.geom_type.dropna())
        if not found <= GEOMETRY_TYPES[geometry_type]:
            problems.append(f'geometry types {sorted(found)}, expected {geometry_type}')

    if 'year' in gdf:
        years = pd.to_numeric(gdf['year'], errors='coerce')
        outside = ~years.between(YEAR_START, YEAR_END)
        if outside.any():
            problems.append(f'{int(outside.sum())} rows with year outside {YEAR_START}-{YEAR_END}')
        if year is not None and not (years == year).all():
            problems.append(f'year column differs from the file name year {year}')

    # Primary metric as in validate_dataset: AADT if the row has it, else AAWT
    if any(c in gdf for c in PRIMARY):
        primary = gdf['AADT'] if 'AADT' in gdf else pd.Series(np.nan, index=gdf.index)
        if 'AAWT' in gdf:
            primary = primary.fillna(gdf['AAWT'])
        primary = pd.to_numeric(primary, errors='coerce')
        if primary.isna().any():
            problems.append(f'{int(primary.isna().sum())} rows without AADT or AAWT')
        outside = (primary < MIN_VALUE) | (primary > MAX_VALUE)
        if outside.any():
            problems.append(f'{int(outside.sum())} rows with flow outside {MIN_VALUE}-{int(MAX_VALUE)}')

    for column, allowed in [('data_kind', DATA_KINDS), ('derivation_class', DERIVATION_CLASSES)]:
        if column in gdf:
            bad = sorted(set(gdf[column].dropna()) - set(allowed))
            if bad:
                problems.append(f'{column} values outside {allowed}: {bad}')
            if gdf[column].isna().any():
                problems.append(f'{column} has missing values')
    if 'metric_type' in gdf and gdf['metric_type'].isna().any():
        problems.append('metric_type has missing values')
    if 'osmid' in gdf:
        osmid = gdf['osmid'].dropna()
        if not osmid.map(lambda v: isinstance(v, str) and v.isdigit()).all():
            problems.append('osmid values are not digit strings')
    return problems


def check_file(path, meta=None):
    path = Path(path)
    match = FILE_PATTERN.match(path.name)
    if match is None:
        return [f'file name does not match {{City}}_{{AADT|AAWT|AADT_AAWT}}_{{year}}.geojson']
    problems = []
    if meta is None:
        try:
            meta = city_metadata(match['city'])
        except KeyError as exc:
            return [str(exc)]
    elif match['city'] != meta['city_name']:
        problems.append(f'file name city {match["city"]} differs from {meta["city_name"]}')
    year = int(match['year'])
    if not YEAR_START <= year <= YEAR_END:
        problems.append(f'file name year {year} outside {YEAR_START}-{YEAR_END}')
    gdf, info = _read(path)
    return problems + frame_problems(gdf, info, geometry_type=meta['geometry_type'],
                                     year=year, label=match['label'])


# Files of one city: {path: problems}
def check_city(city, root=ROOT):
    meta = city_metadata(city)
    folder = Path(root) / meta['folder'] / 'treated'
    paths = sorted(folder.glob('*.geojson'))
    if not paths:
        return {folder: ['no treated GeoJSON files']}
    return {path: check_file(path, meta) for path in paths}


def check_merged(path):
    gdf, info = _read(path)
    problems = frame_problems(gdf, info, merged=True)
    if 'city' in gdf:
        unknown = sorted(set(gdf['city'].dropna()) - set(cities()))
        if unknown:
            problems.append(f'cities missing from cities_metadata.csv: {unknown}')
        for city, sub in gdf.groupby('city'):
            meta = city_metadata(city) if city in cities() else None
            found = set(sub.geom_type.dropna())
            if meta is not None and not found <= GEOMETRY_TYPES[meta['geometry_type']]:
                problems.append(f'{city}: geometry types {sorted(found)}, expected {meta["geometry_type"]}')
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description='Check layer 1 treated files against assets/schema.py')
    parser.add_argument('cities', nargs='*', help='city_name values of cities_metadata.csv')
    parser.add_argument('--all', action='store_true', help='check every city of cities_metadata.csv')
    parser.add_argument('--merged', type=Path, help='merged layer 1 file (.geojson or .geojson.gz)')
    args = parser.parse_args(argv)
    if not (args.cities or args.all or args.merged):
        parser.error('give city names, --all or --merged')

    results = {}
    for city in (cities() if args.all else args.cities):
        results.update(check_city(city))
    if args.merged:
        results[args.merged] = check_merged(args.merged)

    failed = 0
    for path, problems in results.items():
        status = 'OK' if not problems else 'FAIL'
        print(f'{status}  {path}')
        for problem in problems:
            print(f'      - {problem}')
        failed += bool(problems)
    print(f'{len(results) - failed}/{len(results)} files passed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
