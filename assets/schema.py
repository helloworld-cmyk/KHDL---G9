import re
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from .config import YEAR_START, YEAR_END

ASSETS = Path(__file__).resolve().parent
METADATA_PATH = ASSETS / 'cities_metadata.csv'
DERIVATION_MAP_PATH = ASSETS / 'derivation_map.csv'

# Layer 1 columns of treated/{City}_{AADT|AAWT|AADT_AAWT}_{year}.geojson, in file order.
# Kinds: string, int (no missing), float, count (non-negative integer, may be missing),
# bool (true/false/null), date (YYYY-MM-DD).
SCHEMA = {
    'station_id': 'string',
    'year': 'int',
    'AADT': 'float',
    'AAWT': 'float',
    'AADT_aashto': 'float',
    's85': 'float',
    'savg': 'float',
    'raw_name': 'string',
    'raw_oneway': 'bool',
    'raw_direction': 'string',
    'raw_lanes': 'float',
    'raw_techno': 'string',
    'osmid': 'string',
    'osm_name': 'string',
    'osm_type': 'string',
    'osm_lanes': 'float',
    'osm_oneway': 'bool',
    'osm_oneway_implied': 'bool',
    'osm_maxspeed': 'float',
    'osm_distance': 'float',
    'osm_nearest_distance': 'float',
    'osm_n_candidates': 'count',
    'importance_override': 'bool',
    'osm_download_date': 'date',
    'n_valid_days': 'count',
    'n_expected_days': 'count',
    'months_covered': 'count',
    'dow_month_cells': 'count',
    'coverage_known': 'bool',
    'derivation_class': 'string',
    'network_scope': 'string',
    'source_url': 'string',
    'data_kind': 'string',
    'metric_type': 'string',
    'quality_flags': 'string',
}
# Total flow columns; a file has at least one of them
PRIMARY = ('AADT', 'AAWT')
# Heavy vehicles (TR_) and two-wheelers (2W_): flows, shares and speeds
COMPONENT = re.compile(r'^(TR|2W)_')
# Columns added by the merged file
MERGED_SCHEMA = {'city': 'string', 'country': 'string'}

DATA_KINDS = ('observed', 'provider_estimated', 'modelled', 'proxy')
DERIVATION_CLASSES = ('computed_from_hourly', 'computed_from_daily', 'computed_from_monthly',
                      'provider_annual', 'provider_model', 'representative_day')
# Columns filled from cities_metadata.csv where a row has no value
CITY_COLUMNS = ('metric_type', 'data_kind', 'derivation_class', 'network_scope', 'source_url')
GEOMETRY_TYPES = {'Point': {'Point'}, 'LineString': {'LineString'},
                  'MultiLineString': {'LineString', 'MultiLineString'}}

TRUE_VALUES = {'true', '1', '1.0'}
FALSE_VALUES = {'false', '0', '0.0'}


def kind(column, merged=False):
    if column in SCHEMA:
        return SCHEMA[column]
    if merged and column in MERGED_SCHEMA:
        return MERGED_SCHEMA[column]
    if isinstance(column, str) and COMPONENT.match(column):
        return 'float'
    return None


def treated_name(city, label, year):
    return f'{city}_{label}_{year}.geojson'


###########################
### Metadata per city   ###
###########################

@lru_cache(maxsize=None)
def _metadata_table():
    table = pd.read_csv(METADATA_PATH, dtype=str, keep_default_na=False)
    if table.city_name.duplicated().any():
        raise ValueError('cities_metadata.csv has duplicated city_name')
    return table.set_index('city_name', drop=False)


def cities():
    return _metadata_table().city_name.tolist()


def city_metadata(city):
    table = _metadata_table()
    if city not in table.index:
        raise KeyError(f'{city} is not in cities_metadata.csv; choices: {", ".join(table.index)}')
    meta = {key: (value if value != '' else None) for key, value in table.loc[city].items()}
    meta['id_not_stable_across_years'] = meta['id_not_stable_across_years'] == 'True'
    return meta


@lru_cache(maxsize=None)
def _derivation_map():
    table = pd.read_csv(DERIVATION_MAP_PATH, dtype=str, keep_default_na=False)
    return table.set_index('source_value')


# data_kind and quality flag from the way the provider produced each value
def apply_derivation_map(gdf, column='raw_techno'):
    table = _derivation_map()
    values = gdf[column]
    present = values.notna()
    unknown = sorted(set(values[present].astype(str)) - set(table.index))
    if unknown:
        raise ValueError(f'Values of {column} missing from derivation_map.csv: {unknown}')
    gdf = gdf.copy()
    mapped = table.reindex(values[present].astype(str))
    if 'data_kind' not in gdf:
        gdf['data_kind'] = None
    gdf.loc[present, 'data_kind'] = mapped.data_kind.to_numpy()
    flags = gdf['quality_flags'] if 'quality_flags' in gdf else pd.Series(None, index=gdf.index, dtype=object)
    gdf['quality_flags'] = flags
    gdf.loc[present, 'quality_flags'] = [merge_flags(old, new) for old, new
                                         in zip(flags[present], mapped.quality_flag.to_numpy())]
    return gdf


#############################
### Value normalization   ###
#############################

def _missing(value):
    if isinstance(value, (list, tuple, np.ndarray, dict, set)):
        return False
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def merge_flags(*values):
    tokens = []
    for value in values:
        if _missing(value):
            continue
        for token in str(value).split(';'):
            token = token.strip()
            if token and token not in tokens:
                tokens.append(token)
    return ';'.join(tokens) if tokens else None


def to_bool(value):
    if _missing(value):
        return pd.NA
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    text = str(value).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    raise ValueError(f'Not a boolean value: {value!r}')


# Identifier as a string: 4226243.0 -> '4226243'
def to_id(value):
    if _missing(value):
        return None
    if isinstance(value, (list, tuple, np.ndarray, dict, set)):
        raise ValueError(f'Identifier must be a single value: {value!r}')
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f'Identifier must not be a boolean: {value!r}')
    if isinstance(value, (float, np.floating)):
        if not float(value).is_integer():
            raise ValueError(f'Identifier is not an integer: {value!r}')
        return str(int(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    text = str(value).strip()
    return text or None


def to_text(value):
    if _missing(value):
        return None
    text = str(value).strip()
    return text or None


def to_date(value):
    if _missing(value):
        return None
    return pd.Timestamp(value).date().isoformat()


def _cast(series, column):
    column_kind = kind(column, merged=True)
    if column_kind == 'string':
        cast = to_id if column in ('station_id', 'osmid') else to_text
        return pd.Series([cast(v) for v in series], index=series.index, dtype=object)
    if column_kind == 'int':
        if series.isna().any():
            raise ValueError(f'{column} has missing values')
        values = pd.to_numeric(series, errors='raise')
        if not (values == np.round(values)).all():
            raise ValueError(f'{column} has non-integer values')
        return values.astype('int64')
    if column_kind == 'float':
        return pd.to_numeric(series, errors='raise').astype('float64')
    if column_kind == 'count':
        values = pd.to_numeric(series, errors='raise').astype('float64')
        present = values.dropna()
        if (present < 0).any() or not (present == np.round(present)).all():
            raise ValueError(f'{column} must hold non-negative integers')
        return values.round().astype('Int64')
    if column_kind == 'bool':
        return pd.array([to_bool(v) for v in series], dtype='boolean')
    if column_kind == 'date':
        return pd.Series([to_date(v) for v in series], index=series.index, dtype=object)
    raise KeyError(column)


# Meaning of values: checks, flags and city-level columns from the metadata
def normalize_values(gdf, meta):
    if not isinstance(gdf, gpd.GeoDataFrame) or gdf.crs is None:
        raise ValueError('finalize_treated expects a GeoDataFrame with a CRS')
    if 'year' not in gdf:
        raise KeyError('year column is required')
    gdf = gdf.reset_index(drop=True)
    if not gdf.crs.equals('EPSG:4326'):
        gdf = gdf.to_crs('EPSG:4326')
    if gdf.geometry.isna().any() or gdf.geometry.is_empty.any():
        raise ValueError('Missing or empty geometries; run validate_dataset first')
    if gdf.geometry.has_z.any():
        raise ValueError('Geometries have Z coordinates; drop them in the notebook')
    allowed = GEOMETRY_TYPES[meta['geometry_type']]
    found = set(gdf.geom_type)
    if not found <= allowed:
        raise ValueError(f'{meta["city_name"]} expects {sorted(allowed)} geometries, found {sorted(found)}')

    years = pd.to_numeric(gdf['year'], errors='raise')
    outside = ~years.between(YEAR_START, YEAR_END)
    if outside.any():
        raise ValueError(f'{int(outside.sum())} rows outside {YEAR_START}-{YEAR_END}: '
                         f'{sorted(years[outside].unique().tolist())}')

    for column in CITY_COLUMNS:
        if column not in gdf:
            gdf[column] = meta[column]
        else:
            gdf[column] = gdf[column].where(gdf[column].notna(), meta[column])
    city_flags = merge_flags(meta['quality_flags'],
                             'id_not_stable_across_years' if meta['id_not_stable_across_years'] else None)
    row_flags = gdf['quality_flags'] if 'quality_flags' in gdf else [None] * len(gdf)
    gdf['quality_flags'] = [merge_flags(flags, city_flags) for flags in row_flags]

    coverage = gdf['n_valid_days'].notna() if 'n_valid_days' in gdf else pd.Series(False, index=gdf.index)
    if 'coverage_known' not in gdf:
        gdf['coverage_known'] = coverage
    else:
        gdf['coverage_known'] = gdf['coverage_known'].where(gdf['coverage_known'].notna(), coverage)

    bad_kind = set(gdf['data_kind'].dropna()) - set(DATA_KINDS)
    if bad_kind or gdf['data_kind'].isna().any():
        raise ValueError(f'data_kind must be one of {DATA_KINDS}; found {sorted(bad_kind)} or missing values')
    bad_class = set(gdf['derivation_class'].dropna()) - set(DERIVATION_CLASSES)
    if bad_class:
        raise ValueError(f'derivation_class must be one of {DERIVATION_CLASSES}; found {sorted(bad_class)}')
    return gdf


# Cast to SCHEMA: missing columns are added empty, columns outside SCHEMA are dropped
def coerce_schema(gdf):
    if not any(column in gdf for column in PRIMARY):
        raise KeyError('A treated file needs an AADT or AAWT column')
    unknown = [c for c in gdf.columns if c != gdf.geometry.name and kind(c) is None]
    if unknown:
        print('Columns outside the schema, not saved:', ', '.join(map(str, unknown)))
    components = [c for c in gdf.columns if c not in SCHEMA and kind(c) == 'float']
    columns = (['station_id', 'year'] + [c for c in PRIMARY if c in gdf] + components
               + [c for c in SCHEMA if c not in ('station_id', 'year') + PRIMARY])
    out = {}
    for column in columns:
        series = gdf[column] if column in gdf else pd.Series(None, index=gdf.index, dtype=object)
        try:
            out[column] = _cast(series, column)
        except (ValueError, TypeError) as exc:
            raise ValueError(f'Column {column}: {exc}') from exc
    return gpd.GeoDataFrame(out, geometry=gdf.geometry.to_numpy(), crs='EPSG:4326', index=gdf.index)


def file_label(gdf):
    return '_'.join(c for c in PRIMARY if c in gdf)


# SCHEMA types of every known column (merged columns included)
def cast_frame(gdf):
    for column in gdf.columns:
        if column != gdf.geometry.name and kind(column, merged=True) is not None:
            gdf[column] = _cast(gdf[column], column)
    return gdf


# Treated file with SCHEMA types (gpd.read_file gives 1.0/0.0/NaN for booleans with nulls)
def read_treated(path):
    return cast_frame(gpd.read_file(path))


# Normalize values, cast to SCHEMA and write one GeoJSON per year
# city: city_name in cities_metadata.csv; folder: relative to the city folder
def finalize_treated(gdf, city, folder='treated'):
    meta = city_metadata(city)
    gdf = coerce_schema(normalize_values(gdf, meta))
    label = file_label(gdf)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for year in sorted(gdf['year'].unique()):
        sub = gdf[gdf['year'] == year]
        path = folder / treated_name(meta['city_name'], label, int(year))
        sub.to_file(path, driver='GeoJSON', index=False)
        print(f'{year}: saved {len(sub)} rows to {path}')
        paths.append(path)
    return paths
