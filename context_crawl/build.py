import hashlib
from pathlib import Path

import pandas as pd

from traffic_crawl.common import canonical

from .common import FIRST_YEAR, YEARS, years_frame
from .fuel import derive_fuel
from .macro import derive_macro
from .snapshot import file_hashes, latest

# 3B.9, same order as contracts/city_year_context.csv
COLUMNS = [
    'city', 'country', 'year', 'nuts2', 'nuts3', 'uk_lad', 'uk_itl3',
    'fuel_petrol_eur_l', 'fuel_diesel_eur_l', 'fuel_petrol_real', 'fuel_diesel_real',
    'cars_stock', 'cars_per_1000', 'vehicles_scope',
    'population', 'pop_scope',
    'gdp_meur', 'gdp_per_capita_real', 'gdp_scope',
    'no2_mean_ugm3', 'no2_n_stations',
    'rain_days_1mm', 'snow_days', 'temp_mean_c',
    'stringency_mean', 'stringency_mean_workday', 'days_ge_70', 'holidays_workday',
    'snapshot_date', 'data_version',
]
INTEGER_COLUMNS = ['cars_stock', 'population', 'no2_n_stations', 'rain_days_1mm', 'snow_days',
                   'days_ge_70', 'holidays_workday']

# G1 (7.6): source, column checked, city set, minimum cities with >= MIN_YEARS years in 2015-2024
COVERAGE = [
    ('D3', 'fuel_petrol_real', 'series'),
    ('D4', 'cars_per_1000', 'series'),
    ('D1b', 'population', 'series'),
    ('D5', 'gdp_per_capita_real', 'series'),
    ('D6', 'no2_mean_ugm3', 'all'),
    ('D7', 'temp_mean_c', None),
]
MIN_CITIES = 20
MIN_YEARS = 5
G1_LAST_YEAR = 2024


def collect(external, sources, cities):
    """Merge the latest snapshot of every source onto the city x year frame."""
    external = Path(external)
    table = years_frame(cities).set_index(['city', 'year'])
    used, dates, missing = [], [], []
    for source in sources:
        snapshot = latest(external / source.PATH)
        if snapshot is None:
            missing.append(source.ID)
            continue
        frame = source.to_city_year(snapshot, cities)
        if frame.duplicated(['city', 'year']).any():
            raise ValueError(f'{source.ID}: duplicate city, year rows')
        frame = frame.set_index(['city', 'year'])
        frame = frame[frame.index.isin(table.index)]
        table = table.combine_first(frame)
        used += [[f'{source.PATH}/{snapshot.name}/{rel}', sha] for rel, sha in file_hashes(snapshot).items()]
        dates.append(snapshot.name)
    return table, used, dates, missing


def build_table(external, sources, cities):
    table, used, dates, missing = collect(external, sources, cities)
    table = derive_macro(table)
    table = derive_fuel(table).reset_index()
    table = cities[['city', 'country', 'nuts2', 'nuts3', 'uk_lad', 'uk_itl3']].merge(table, on='city')
    for column in COLUMNS:
        if column not in table:
            table[column] = pd.NA
    for column in INTEGER_COLUMNS:
        table[column] = pd.to_numeric(table[column], errors='coerce').round().astype('Int64')
    table['snapshot_date'] = max(dates) if dates else pd.NA
    table['data_version'] = hashlib.sha256(canonical(sorted(used)).encode()).hexdigest()[:12]
    table = table[COLUMNS].sort_values(['city', 'year']).reset_index(drop=True)
    return table, missing


def coverage(table, series_cities=None):
    rows = []
    window = table[table['year'].between(FIRST_YEAR, G1_LAST_YEAR)]
    for code, column, scope in COVERAGE:
        if scope == 'series' and series_cities is not None:
            pool = sorted(set(series_cities) & set(table['city']))
            label = 'chuoi_nhieu_nam'
        else:
            pool = sorted(table['city'].unique())
            label = 'tat_ca'
        values = window[window['city'].isin(pool)].dropna(subset=[column])
        years_per_city = values.groupby('city')['year'].nunique()
        with_data = table.dropna(subset=[column])
        last_year = int(with_data['year'].max()) if len(with_data) else None
        enough = int((years_per_city >= MIN_YEARS).sum())
        if scope is None:
            verdict, reason = 'khong_xet', 'không thuộc cổng G1'
        elif scope == 'series' and series_cities is None:
            verdict, reason = 'chua_ket_luan', 'thiếu danh sách thành phố có chuỗi nhiều năm (--series)'
        elif enough >= MIN_CITIES:
            verdict, reason = 'dat', f'{enough} thành phố có ít nhất {MIN_YEARS} năm trong {FIRST_YEAR}-{G1_LAST_YEAR}'
        else:
            verdict, reason = 'khong_dat', f'chỉ {enough} thành phố có ít nhất {MIN_YEARS} năm trong {FIRST_YEAR}-{G1_LAST_YEAR}'
        rows.append({
            'nguon': code, 'cot': column, 'tap_thanh_pho': label, 'so_thanh_pho_xet': len(pool),
            'so_thanh_pho_co_so_lieu': int(with_data['city'].nunique()),
            'so_thanh_pho_du_nam': enough, 'nam_cuoi': last_year,
            'nguong': f'>= {MIN_CITIES} thành phố, >= {MIN_YEARS} năm' if scope else '',
            'ket_luan_g1': verdict, 'ly_do': reason,
        })
    frame = pd.DataFrame(rows)
    frame['nam_cuoi'] = frame['nam_cuoi'].astype('Int64')
    frame['data_version'] = table['data_version'].iloc[0] if len(table) else pd.NA
    return frame


def series_cities_from(path):
    frame = pd.read_csv(path, usecols=['city'])
    return sorted(frame['city'].dropna().unique())


def write(table, coverage_frame, output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(output, index=False, encoding='utf-8')
    coverage_frame.to_csv(output.parent / 'do_phu.csv', index=False, encoding='utf-8')
    return output.parent / 'do_phu.csv'


__all__ = ['COLUMNS', 'YEARS', 'build_table', 'coverage', 'write', 'series_cities_from']
