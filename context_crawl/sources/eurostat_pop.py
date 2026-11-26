"""Eurostat D1b source: uniform NUTS3 population (demo_r_pjanaggr3)."""

import json

import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, jsonstat_frame, only_file, request

ID = 'd1b_eurostat_pop'
PATH = 'eurostat/pop'
NAME = 'Eurostat demo_r_pjanaggr3 (NUTS3 population)'
VERSION = 'demo_r_pjanaggr3 TOTAL'
LICENSE = 'CC BY 4.0 (Eurostat)'
NUTS3_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_r_pjanaggr3'
NUTS3_FILE = 'demo_r_pjanaggr3.json'

# Prefer NUTS 2024 codes where Eurostat migrated historical NUTS 2021 series (full 2015-2025 span)
NUTS3_ALIASES = {
    'NL329': ('NL32B', 'NL329'),
    'PT170': ('PT1A0', 'PT170'),
    'NO081': ('NO081', 'NO011'),
}


def fetch(dest, cities):
    non_uk = cities[cities['geo'] != 'UK']
    nuts3_codes = set()
    for code in non_uk['nuts3'].dropna():
        nuts3_codes.update(NUTS3_ALIASES.get(code, (code,)))
    params_n3 = [
        ('format', 'JSON'),
        ('lang', 'EN'),
        ('sex', 'T'),
        ('age', 'TOTAL'),
        ('sinceTimePeriod', str(FIRST_YEAR)),
    ] + [('geo', g) for g in sorted(nuts3_codes)]
    n3_data = request(NUTS3_URL, params=params_n3).json()
    (dest / NUTS3_FILE).write_text(
        json.dumps(n3_data, ensure_ascii=False, sort_keys=True, indent=1),
        encoding='utf-8',
    )
    return {
        'version': f"demo_r_pjanaggr3 {n3_data.get('updated', 'unknown')}"
    }


def _parse_nuts3(snapshot, non_uk):
    data = json.loads(only_file(snapshot, NUTS3_FILE).read_text(encoding='utf-8'))
    long = jsonstat_frame(data)
    if long.empty:
        return pd.DataFrame(columns=['city', 'year', 'population', 'pop_scope'])
    long['year'] = pd.to_numeric(long['time'], errors='coerce')
    long = long.dropna(subset=['year', 'value']).copy()
    long['year'] = long['year'].astype(int)
    long = long[long['year'].between(FIRST_YEAR, LAST_YEAR)]
    rows = []
    for _, crow in non_uk.iterrows():
        n3 = crow['nuts3']
        if not n3:
            continue
        aliases = NUTS3_ALIASES.get(n3, (n3,))
        frames = []
        for rank, alias in enumerate(aliases):
            sub = long[long['geo'] == alias].copy()
            if not sub.empty:
                sub['_rank'] = rank
                sub['city'] = crow['city']
                frames.append(sub)
        if frames:
            comb = pd.concat(frames, ignore_index=True).sort_values(['year', '_rank'])
            comb = comb.drop_duplicates(['city', 'year'], keep='first')
            comb['population'] = pd.to_numeric(comb['value'], errors='coerce').round()
            comb['pop_scope'] = 'nuts3'
            rows.append(comb[['city', 'year', 'population', 'pop_scope']])
    return (
        pd.concat(rows, ignore_index=True)
        if rows
        else pd.DataFrame(columns=['city', 'year', 'population', 'pop_scope'])
    )


def to_city_year(snapshot, cities):
    non_uk = cities[cities['geo'] != 'UK'][['city', 'nuts3']].copy()
    return _parse_nuts3(snapshot, non_uk)
