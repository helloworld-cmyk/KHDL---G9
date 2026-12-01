"""Eurostat D4 source: passenger cars at NUTS2 (tran_r_vehst) + country fallback (road_eqs_carhab)."""

import json

import numpy as np
import pandas as pd

from ..common import FIRST_YEAR, jsonstat_frame, only_file, per_city, request

ID = 'd4_eurostat_vehicles'
PATH = 'eurostat/vehicles'
NAME = 'Eurostat tran_r_vehst (NUTS2 passenger cars) and road_eqs_carhab (country fallback)'
VERSION = 'tran_r_vehst; road_eqs_carhab'
LICENSE = 'CC BY 4.0 (Eurostat)'
SOURCE_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/tran_r_vehst'
CARHAB_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/road_eqs_carhab'
VEHST_FILE = 'tran_r_vehst.json'
CARHAB_FILE = 'road_eqs_carhab.json'

# Map NUTS 2021 codes in city_region_codes.csv to earlier/later Eurostat NUTS vintages
NUTS2_ALIASES = {
    'PT17': ('PT17', 'PT1A'),
    'NO08': ('NO08', 'NO01'),
}


def fetch(dest, cities):
    non_uk = cities[cities['geo'] != 'UK']
    nuts2_codes = set()
    for code in non_uk['nuts2'].dropna():
        nuts2_codes.update(NUTS2_ALIASES.get(code, (code,)))

    params_v = [
        ('format', 'JSON'),
        ('lang', 'EN'),
        ('vehicle', 'CAR'),
        ('unit', 'NR'),
        ('unit', 'P_THAB'),
        ('sinceTimePeriod', str(FIRST_YEAR)),
    ] + [('geo', g) for g in sorted(nuts2_codes)]
    veh_data = request(SOURCE_URL, params=params_v).json()
    (dest / VEHST_FILE).write_text(
        json.dumps(veh_data, ensure_ascii=False, sort_keys=True, indent=1),
        encoding='utf-8',
    )

    geos = sorted(set(non_uk['geo']))
    params_c = [
        ('format', 'JSON'),
        ('lang', 'EN'),
        ('sinceTimePeriod', str(FIRST_YEAR)),
    ] + [('geo', g) for g in geos]
    carhab_data = request(CARHAB_URL, params=params_c).json()
    (dest / CARHAB_FILE).write_text(
        json.dumps(carhab_data, ensure_ascii=False, sort_keys=True, indent=1),
        encoding='utf-8',
    )
    return {
        'version': f"tran_r_vehst {veh_data.get('updated', 'unknown')}; "
                   f"road_eqs_carhab {carhab_data.get('updated', 'unknown')}"
    }


def _pivot_nuts2_vehicles(veh_data):
    long = jsonstat_frame(veh_data)
    if long.empty:
        return pd.DataFrame(columns=['geo', 'year', 'cars_stock', 'cars_per_1000'])
    long['year'] = pd.to_numeric(long['time'], errors='coerce')
    long = long.dropna(subset=['year']).copy()
    long['year'] = long['year'].astype(int)
    wide = long.pivot_table(index=['geo', 'year'], columns='unit', values='value', aggfunc='first').reset_index()
    wide = wide.rename(columns={'NR': 'cars_stock', 'P_THAB': 'cars_per_1000'})
    for col in ('cars_stock', 'cars_per_1000'):
        if col not in wide.columns:
            wide[col] = np.nan
    return wide[['geo', 'year', 'cars_stock', 'cars_per_1000']]


def to_city_year(snapshot, cities):
    non_uk = cities[cities['geo'] != 'UK'][['city', 'geo', 'nuts2']].copy()
    veh_data = json.loads(only_file(snapshot, VEHST_FILE).read_text(encoding='utf-8'))
    nuts2_df = _pivot_nuts2_vehicles(veh_data)

    # Resolve each city's NUTS2 code across NUTS 2021 + NUTS 2024/2016 aliases
    nuts2_rows = []
    for _, crow in non_uk.iterrows():
        n2 = crow['nuts2']
        if not n2:
            continue
        aliases = NUTS2_ALIASES.get(n2, (n2,))
        city_frames = []
        for rank, alias in enumerate(aliases):
            sub = nuts2_df[nuts2_df['geo'] == alias].copy()
            if not sub.empty:
                sub['_rank'] = rank
                sub['city'] = crow['city']
                city_frames.append(sub)
        if city_frames:
            combined = pd.concat(city_frames, ignore_index=True).sort_values(['year', '_rank'])
            # Prefer primary NUTS 2021 code when both exist in the same year
            combined = combined.drop_duplicates(subset=['city', 'year'], keep='first')
            combined['vehicles_scope'] = 'nuts2'
            nuts2_rows.append(
                combined[['city', 'year', 'cars_stock', 'cars_per_1000', 'vehicles_scope']]
            )

    nuts2_out = (
        pd.concat(nuts2_rows, ignore_index=True)
        if nuts2_rows
        else pd.DataFrame(columns=['city', 'year', 'cars_stock', 'cars_per_1000', 'vehicles_scope'])
    )

    # Country-level fallback (cars_per_1000 only; keep cars_stock NaN so scopes never mix)
    carhab_path = snapshot / CARHAB_FILE
    if not carhab_path.exists():
        return nuts2_out
    carhab_data = json.loads(carhab_path.read_text(encoding='utf-8'))
    ch_long = jsonstat_frame(carhab_data)
    if ch_long.empty:
        return nuts2_out
    ch_long['year'] = pd.to_numeric(ch_long['time'], errors='coerce')
    ch_long = ch_long.dropna(subset=['year', 'value']).copy()
    ch_long['year'] = ch_long['year'].astype(int)
    ch_long = ch_long.rename(columns={'value': 'cars_per_1000'})[['geo', 'year', 'cars_per_1000']]
    ch_city = per_city(non_uk, ch_long, 'geo')
    ch_city['cars_stock'] = np.nan
    ch_city['vehicles_scope'] = 'country'

    if nuts2_out.empty:
        return ch_city[['city', 'year', 'cars_stock', 'cars_per_1000', 'vehicles_scope']]

    # Keep one consistent boundary scope per city across all years so F10
    # regressions never observe artificial step jumps between NUTS2 and country.
    n2_counts = (
        nuts2_out[nuts2_out['year'].between(FIRST_YEAR, 2024) & nuts2_out['cars_per_1000'].notna()]
        .groupby('city')['year']
        .nunique()
        .to_dict()
    )
    ch_counts = (
        ch_city[ch_city['year'].between(FIRST_YEAR, 2024) & ch_city['cars_per_1000'].notna()]
        .groupby('city')['year']
        .nunique()
        .to_dict()
    )

    parts = []
    for city in non_uk['city']:
        n2_n = n2_counts.get(city, 0)
        ch_n = ch_counts.get(city, 0)
        if n2_n >= 5 or (n2_n > 0 and ch_n == 0):
            parts.append(nuts2_out[nuts2_out['city'] == city])
        elif ch_n > 0:
            parts.append(ch_city[ch_city['city'] == city])
    if not parts:
        return pd.DataFrame(columns=['city', 'year', 'cars_stock', 'cars_per_1000', 'vehicles_scope'])
    return pd.concat(parts, ignore_index=True)[
        ['city', 'year', 'cars_stock', 'cars_per_1000', 'vehicles_scope']
    ]
