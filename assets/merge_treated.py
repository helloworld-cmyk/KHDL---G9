import argparse
import gzip
import shutil
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from .check_treated import FILE_PATTERN, check_merged
from .schema import PRIMARY, SCHEMA, cast_frame, cities, city_metadata, kind, read_treated

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'harmonized_traffic_data' / 'traffic_paper_v2.geojson.gz'
PRECISION = 7


# Treated files of one city (every GeoJSON of treated/ must follow the file name pattern)
def city_files(city, root=ROOT):
    folder = Path(root) / city_metadata(city)['folder'] / 'treated'
    paths = sorted(folder.glob('*.geojson'))
    wrong = [p.name for p in paths if (m := FILE_PATTERN.match(p.name)) is None or m['city'] != city]
    if wrong:
        raise ValueError(f'{city}: unexpected files in {folder}: {wrong}')
    return paths


def column_order(columns):
    components = sorted(c for c in columns if c not in SCHEMA and kind(c) == 'float')
    head = ['city', 'country', 'station_id', 'year'] + [c for c in PRIMARY if c in columns] + components
    rest = [c for c in SCHEMA if c not in head and c in columns]
    return head + rest + ['geometry']


# Layer 1 of every city: (merged GeoDataFrame, dropped rows with reason, cities without files)
def merge(city_names=None, root=ROOT):
    frames, missing = [], []
    for city in city_names or cities():
        meta = city_metadata(city)
        if meta['status'] != 'run':
            continue
        paths = city_files(city, root)
        if not paths:
            missing.append(city)
            continue
        for path in paths:
            gdf = read_treated(path)
            gdf.insert(0, 'country', meta['country'])
            gdf.insert(0, 'city', city)
            frames.append(gdf)
    if not frames:
        raise ValueError('No treated files found')
    merged = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry='geometry', crs='EPSG:4326')
    merged = cast_frame(merged[column_order(merged.columns)])

    geometry = merged.geometry
    broken = geometry.isna() | geometry.is_empty | ~geometry.is_valid
    values = merged.drop(columns='geometry').astype(str)
    values['wkb'] = shapely.to_wkb(geometry.to_numpy(), hex=True)
    duplicated = values.duplicated(keep='first') & ~broken
    dropped = pd.DataFrame({
        'city': merged['city'], 'year': merged['year'], 'station_id': merged['station_id'],
        'reason': None, 'geometry_wkt': geometry.to_wkt(),
    })
    dropped.loc[duplicated, 'reason'] = 'exact_duplicate_row'
    dropped.loc[broken, 'reason'] = 'missing_empty_or_invalid_geometry'
    dropped = dropped[dropped.reason.notna()].reset_index(drop=True)
    merged = merged[~(broken | duplicated)].reset_index(drop=True)
    return merged, dropped, missing


def write_gz(gdf, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        plain = Path(folder) / path.name.removesuffix('.gz')
        gdf.to_file(plain, driver='GeoJSON', layer_options={'COORDINATE_PRECISION': PRECISION})
        partial = path.with_name(path.name + '.part')
        with open(plain, 'rb') as source, gzip.open(partial, 'wb') as target:
            shutil.copyfileobj(source, target)
        partial.replace(path)
    return path


def counts(gdf):
    return gdf.groupby(['city', 'year']).size().rename('rows').reset_index()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Merge the layer 1 treated files into one GeoJSON')
    parser.add_argument('cities', nargs='*', help='city_name values of cities_metadata.csv (default: all)')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)

    merged, dropped, missing = merge(args.cities or None)
    path = write_gz(merged, args.output)
    stem = path.name.removesuffix('.geojson.gz')
    dropped.to_csv(path.with_name(stem + '_dropped.csv'), index=False, encoding='utf-8')
    counts(merged).to_csv(path.with_name(stem + '_counts.csv'), index=False, encoding='utf-8')
    print(f'{len(merged)} rows, {merged.city.nunique()} cities -> {path}')
    print(f'{len(dropped)} rows dropped:', dropped.reason.value_counts().to_dict())
    if missing:
        print('Cities without treated files:', ', '.join(missing))
    problems = check_merged(path)
    for problem in problems:
        print('   ', problem)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
