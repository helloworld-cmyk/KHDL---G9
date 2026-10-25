import argparse
import gzip
import re
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from .config import YEAR_START, YEAR_END
from .merge_treated import OUTPUT as MERGED
from .schema import cast_frame, cities, city_metadata, merge_flags

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / 'harmonized_traffic_data' / 'traffic_clean.parquet'
QUALITY = ROOT / 'harmonized_traffic_data' / 'quality_by_city.csv'

MIN_VALUE, MAX_VALUE = 2, 2e5
# Same distance as the largest search radius of points_matching
MOVED_METRES = 18
GRID_METRES = 10
GRID_CRS = 'EPSG:3035'
TOTAL_FLAG = 'source_total_of_directions'
COPIES_FLAG = 'same_value_copies'
MULTI_FLAG = 'multi_geometry_id'
FLOW_COMPONENT = re.compile(r'^(TR|2W)_(AADT|AAWT)$')
NOT_LABEL_KINDS = ('modelled', 'provider_estimated')
OSM_COLUMNS = ['osmid', 'osm_name', 'osm_type', 'osm_lanes', 'osm_oneway', 'osm_oneway_implied', 'osm_maxspeed',
               'osm_distance', 'osm_nearest_distance', 'osm_n_candidates', 'importance_override',
               'osm_download_date']
COLUMNS = (['city', 'country', 'year', 'location_id', 'location_id_kind', 'direction', 'metric_type', 'value',
            'data_kind', 'flow_scope', 'flow_scope_source'] + OSM_COLUMNS
           + ['osm_match_status', 'n_valid_days', 'n_expected_days', 'months_covered', 'coverage_known',
              's85', 'savg', 'tr_pct', 'tr_savg', 'tr_s85', 'lon', 'lat', 'quality_flags', 'ml_label_ok', 'geometry'])


def read_merged(path=MERGED):
    path = Path(path)
    if path.suffix == '.gz':
        with gzip.open(path) as stream:
            return cast_frame(gpd.read_file(stream))
    return cast_frame(gpd.read_file(path))


# Metric of a total flow column from the metric_type of the city ('AADT;AAWT', 'AAWT_as_AADT', 'AADT_modelled'...)
def column_metric(metric_types, column):
    for token in str(metric_types).split(';'):
        if token == column or token.endswith('_as_' + column) or token.startswith(column + '_'):
            return token
    return column


# One representative point per row: the point itself, or the middle of a line
def representative_points(geometry):
    lines = geometry.geom_type.isin(['LineString', 'MultiLineString'])
    points = geometry.copy()
    points[lines] = geometry[lines].interpolate(0.5, normalized=True)
    return gpd.GeoSeries(points, crs=geometry.crs)


# Direction counted by the sensor: True one direction, False both, NA unknown
def counted_one_direction(rows):
    sensor = rows['raw_oneway'].astype('boolean')
    level = rows['city'].map({city: city_metadata(city)['direction'] or '' for city in rows['city'].unique()})
    city_level = pd.array([False if d in ('Both', 'Lines-Both') else True if 'Oneway' in d else pd.NA for d in level],
                          dtype='boolean')
    source = np.where(sensor.notna(), 'sensor', np.where(pd.notna(city_level), 'city_level', 'none'))
    return sensor.fillna(pd.Series(city_level, index=rows.index)), pd.Series(source, index=rows.index)


def flow_scope(one_direction, implied):
    scope = pd.Series('unknown', index=one_direction.index, dtype=object)
    both, one = one_direction.eq(False).fillna(False), one_direction.eq(True).fillna(False)
    oneway_way, twoway_way = implied.eq(True).fillna(False), implied.eq(False).fillna(False)
    scope[both & twoway_way] = 'whole_road'
    scope[both & oneway_way] = 'both_on_oneway_way'
    scope[one & ~oneway_way] = 'one_direction'
    scope[one & oneway_way] = 'whole_road'
    return scope


def long_rows(layer1):
    rows = []
    for column in ['AADT', 'AAWT']:
        if column not in layer1:
            continue
        part = layer1[layer1[column].notna()].copy()
        part['metric_type'] = [column_metric(m, column) for m in part['metric_type']]
        part['value'] = part[column]
        part['base_metric'] = column
        part['total_row'] = True
        part['tr_pct'] = part[f'TR_pct_{column}'] if f'TR_pct_{column}' in part else np.nan
        rows.append(part)
        for component in [c for c in layer1.columns if (m := FLOW_COMPONENT.match(c)) and m.group(2) == column]:
            sub = layer1[layer1[component].notna()].copy()
            prefix = component.split('_')[0] + '_'
            sub['metric_type'] = [prefix + column_metric(m, column) for m in sub['metric_type']]
            sub['value'] = sub[component]
            sub['base_metric'] = column
            sub['total_row'] = False
            # Speeds and shares belong to the total flow row
            sub[['s85', 'savg']] = np.nan
            sub['tr_pct'] = np.nan
            for name in ['TR_savg', 'TR_s85']:
                if name in sub:
                    sub[name] = np.nan
            rows.append(sub)
    out = pd.concat(rows, ignore_index=True)
    out['tr_savg'] = out['TR_savg'] if 'TR_savg' in out else np.nan
    out['tr_s85'] = out['TR_s85'] if 'TR_s85' in out else np.nan
    return gpd.GeoDataFrame(out, geometry='geometry', crs='EPSG:4326')


def add_flag(flags, mask, flag):
    return pd.Series([merge_flags(old, flag) if hit else old for old, hit in zip(flags, mask)], index=flags.index)


# Largest distance between two positions (0 for a single position)
def spread(xy):
    if len(xy) < 2:
        return 0.0
    return np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(-1)).max()


def build(layer1):
    layer1 = layer1.reset_index(drop=True)
    points = representative_points(layer1.geometry)
    grid = points.to_crs(GRID_CRS)
    layer1['lon'], layer1['lat'] = points.x, points.y
    layer1['grid_x'], layer1['grid_y'] = grid.x, grid.y

    one_direction, source = counted_one_direction(layer1)
    layer1['flow_scope'] = flow_scope(one_direction, layer1['osm_oneway_implied'].astype('boolean'))
    layer1['flow_scope_source'] = source
    raw_oneway = layer1['raw_oneway'].astype('boolean')
    layer1['direction'] = np.where(raw_oneway.eq(False).fillna(False), 'both',
                                   np.where(raw_oneway.eq(True).fillna(False) & layer1['raw_direction'].notna(),
                                            layer1['raw_direction'], 'unknown'))

    source_id = layer1['station_id'].notna()
    derived = (np.floor(layer1['grid_x'] / GRID_METRES).astype('Int64').astype(str) + '_'
               + np.floor(layer1['grid_y'] / GRID_METRES).astype('Int64').astype(str) + '|' + layer1['direction'])
    layer1['location_id'] = layer1['station_id'].where(source_id, derived)
    layer1['location_id_kind'] = np.where(source_id, 'source_id', 'geometry_derived')
    layer1['osm_match_status'] = np.where(layer1['osmid'].notna(), 'matched',
                                          np.where(layer1['osm_download_date'].notna(), 'no_candidate', 'not_run'))

    # Same source id and direction, positions more than MOVED_METRES apart between years.
    # Several positions within one year (one id for several segments) is not a move.
    moved = pd.Series(False, index=layer1.index)
    multi = pd.Series(False, index=layer1.index)
    located = layer1[source_id & layer1['grid_x'].notna()]
    for _, group in located.groupby(['city', 'location_id', 'direction'])[['year', 'grid_x', 'grid_y']]:
        positions = group.drop_duplicates()
        if len(positions[['grid_x', 'grid_y']].drop_duplicates()) < 2:
            continue
        by_year = [xy.to_numpy() for _, xy in positions.groupby('year')[['grid_x', 'grid_y']]]
        if max(spread(xy) for xy in by_year) > MOVED_METRES:
            multi[group.index] = True
        elif spread(np.array([xy.mean(axis=0) for xy in by_year])) > MOVED_METRES:
            moved[group.index] = True
    layer1['quality_flags'] = add_flag(layer1['quality_flags'], moved, 'station_moved')
    layer1['quality_flags'] = add_flag(layer1['quality_flags'], multi, MULTI_FLAG)

    # Rows of a station and year that also has a total of both directions
    has_total = layer1['quality_flags'].fillna('').str.split(';').map(lambda f: TOTAL_FLAG in f)
    with_total = has_total.groupby([layer1['city'], layer1['station_id'], layer1['year']], dropna=False).transform('any')
    layer1['direction_row_with_total'] = with_total & ~has_total & source_id

    rows = long_rows(layer1)

    key = ['city', 'location_id', 'year', 'direction', 'metric_type']
    duplicate = rows.duplicated(key, keep=False)
    rows['quality_flags'] = add_flag(rows['quality_flags'], duplicate, 'duplicate_key')
    # Same value and same OSM way on every row of a key: copies of one measurement, the first one is a label
    copies = pd.Series(False, index=rows.index)
    if duplicate.any():
        grouped = rows[duplicate].assign(osmid=rows['osmid'].fillna('')).groupby(key)
        copies[duplicate] = (grouped['value'].transform('nunique').eq(1)
                             & grouped['osmid'].transform('nunique').eq(1)).to_numpy()
    rows['quality_flags'] = add_flag(rows['quality_flags'], copies, COPIES_FLAG)
    not_label = duplicate & ~(copies & ~rows.duplicated(key, keep='first'))

    total_key = ['city', 'location_id', 'year', 'direction', 'base_metric']
    totals = rows[rows['total_row']].groupby(total_key)['value'].max().rename('total_value')
    rows = rows.join(totals, on=total_key)
    in_range = np.where(rows['total_row'], rows['value'].between(MIN_VALUE, MAX_VALUE),
                        (rows['value'] >= 0) & (rows['total_value'].isna() | (rows['value'] <= rows['total_value'])))
    rows['ml_label_ok'] = (rows['year'].between(YEAR_START, YEAR_END)
                           & ~rows['data_kind'].isin(NOT_LABEL_KINDS)
                           & pd.Series(in_range, index=rows.index)
                           & rows.geometry.notna() & ~rows.geometry.is_empty
                           & rows['location_id'].notna()
                           & ~not_label
                           & ~rows['direction_row_with_total'])
    return gpd.GeoDataFrame(rows[COLUMNS], geometry='geometry', crs='EPSG:4326')


def quality(layer1, clean):
    records = []
    for city in cities():
        meta = city_metadata(city)
        a, b = layer1[layer1.city == city], clean[clean.city == city]
        record = dict(city=city, country=meta['country'], status=meta['status'], layer1_rows=len(a),
                      clean_rows=len(b), notes=meta['notes'])
        if len(a):
            record.update(
                years=f'{int(a.year.min())}-{int(a.year.max())}', n_years=a.year.nunique(),
                locations=b.location_id.nunique(),
                missing_osm_oneway=round(float(a.osm_oneway.isna().mean()), 4),
                missing_osm_oneway_implied=round(float(a.osm_oneway_implied.isna().mean()), 4),
                osm_matched=round(float(a.osmid.notna().mean()), 4),
                coverage_known=round(float(a.coverage_known.fillna(False).astype(bool).mean()), 4),
                median_months_covered=a.months_covered.median(),
                ml_label_ok=round(float(b.ml_label_ok.mean()), 4) if len(b) else np.nan,
                duplicate_key_rows=int(b.quality_flags.fillna('').str.contains('duplicate_key').sum()),
                same_value_copies_rows=int(b.quality_flags.fillna('').str.contains(COPIES_FLAG).sum()),
                station_moved_rows=int(b.quality_flags.fillna('').str.contains('station_moved').sum()),
                metric_types=';'.join(sorted(b.metric_type.unique())),
                data_kinds=';'.join(sorted(b.data_kind.unique())),
            )
        elif meta['status'] == 'run':
            record['status'] = 'no treated files'
        records.append(record)
    return pd.DataFrame(records)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Build the layer 2 table traffic_clean.parquet from layer 1')
    parser.add_argument('--input', type=Path, default=MERGED)
    parser.add_argument('--output', type=Path, default=CLEAN)
    parser.add_argument('--quality', type=Path, default=QUALITY)
    args = parser.parse_args(argv)
    layer1 = read_merged(args.input)
    clean = build(layer1)
    clean.to_parquet(args.output)
    report = quality(layer1, clean)
    report.to_csv(args.quality, index=False, encoding='utf-8')
    print(f'{len(clean)} rows ({int(clean.ml_label_ok.sum())} ml_label_ok) -> {args.output}')
    print(f'quality -> {args.quality}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
