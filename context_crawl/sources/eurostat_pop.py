"""Eurostat D1b source: city population (urb_cpop1) with consistent NUTS3 fallback (demo_r_pjanaggr3)."""

import json

import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, jsonstat_frame, only_file, request

ID = 'd1b_eurostat_pop'
PATH = 'eurostat/pop'
NAME = 'Eurostat urb_cpop1 (Urban Audit city) and demo_r_pjanaggr3 (NUTS3 fallback)'
VERSION = 'urb_cpop1 DE1001V; demo_r_pjanaggr3 TOTAL'
LICENSE = 'CC BY 4.0 (Eurostat)'
SOURCE_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/urb_cpop1'
NUTS3_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_r_pjanaggr3'
URB_FILE = 'urb_cpop1.json'
NUTS3_FILE = 'demo_r_pjanaggr3.json'

# Verified Eurostat Urban Audit city codes (prefer core city *C matching city_name)
URB_CITY_CODES = {
    'Vienna': 'AT001C',
    'Zurich': 'CH002C',
    'Geneva': 'CH003C',
    'Brno': 'CZ002C',
    'Berlin': 'DE001C',
    'Hamburg': 'DE002C',
    'Copenhagen': 'DK001C',
    'Madrid': 'ES001C',
    'Barcelona': 'ES002C',
    'Valencia': 'ES003C',
    'Helsinki': 'FI001C',
    'Paris': 'FR001C',
    'Lyon': 'FR002C',
    'Lille': 'FR003C',
    'Marseille': 'FR004C',
    'Bordeaux': 'FR005C',
    'Toulouse': 'FR006C',
    'Rouen': 'FR010C',
    'Montpellier': 'FR011C',
    'Grenoble': 'FR012C',
    'Rennes': 'FR016C',
    'Dublin': 'IE001C',
    'Milan': 'IT002C',
    'Luxembourg': 'LU001C',
    'Amsterdam': 'NL001C',
    'Oslo': 'NO001C',
    'Lisbon': 'PT001C',
    'Stockholm': 'SE001C',
    'Malmo': 'SE003C',
}

# Map NUTS 2021 codes to NUTS 2024 / NUTS 2016 equivalents
NUTS3_ALIASES = {
    'NL329': ('NL329', 'NL32B'),
    'PT170': ('PT170', 'PT1A0'),
    'NO081': ('NO081', 'NO011'),
}

MIN_CITY_SCOPE_YEARS = 5


def fetch(dest, cities):
    non_uk = cities[cities['geo'] != 'UK']
    urb_codes = sorted({URB_CITY_CODES[c] for c in non_uk['city'] if c in URB_CITY_CODES})
    params_urb = [
        ('format', 'JSON'),
        ('lang', 'EN'),
        ('indic_ur', 'DE1001V'),
        ('sinceTimePeriod', str(FIRST_YEAR)),
    ] + [('cities', c) for c in urb_codes]
    urb_data = request(SOURCE_URL, params=params_urb).json()
    (dest / URB_FILE).write_text(
        json.dumps(urb_data, ensure_ascii=False, sort_keys=True, indent=1),
        encoding='utf-8',
    )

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
        'version': f"urb_cpop1 {urb_data.get('updated', 'unknown')}; "
                   f"demo_r_pjanaggr3 {n3_data.get('updated', 'unknown')}"
    }


def _parse_urb(snapshot):
    path = snapshot / URB_FILE
    if not path.exists():
        return pd.DataFrame(columns=['city', 'year', 'population', 'pop_scope'])
    data = json.loads(path.read_text(encoding='utf-8'))
    long = jsonstat_frame(data)
    if long.empty:
        return pd.DataFrame(columns=['city', 'year', 'population', 'pop_scope'])
    code_to_city = {v: k for k, v in URB_CITY_CODES.items()}
    long['city'] = long['cities'].map(code_to_city)
    long['year'] = pd.to_numeric(long['time'], errors='coerce')
    long = long.dropna(subset=['city', 'year', 'value']).copy()
    long['year'] = long['year'].astype(int)
    long = long[long['year'].between(FIRST_YEAR, LAST_YEAR)]
    long['population'] = pd.to_numeric(long['value'], errors='coerce').round()
    long['pop_scope'] = 'city'
    return long[['city', 'year', 'population', 'pop_scope']]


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
    urb = _parse_urb(snapshot)
    nuts3 = _parse_nuts3(snapshot, non_uk)

    # Keep one consistent boundary scope per city across all years so F10
    # regressions never observe artificial step jumps between city and NUTS3.
    urb_counts = (
        urb[urb['year'].between(FIRST_YEAR, 2024)]
        .groupby('city')['year']
        .nunique()
        .to_dict()
    )
    n3_counts = (
        nuts3[nuts3['year'].between(FIRST_YEAR, 2024)]
        .groupby('city')['year']
        .nunique()
        .to_dict()
    )

    parts = []
    for city in non_uk['city']:
        u_n = urb_counts.get(city, 0)
        n3_n = n3_counts.get(city, 0)
        if u_n >= MIN_CITY_SCOPE_YEARS or (u_n > 0 and n3_n == 0):
            parts.append(urb[urb['city'] == city])
        elif n3_n > 0:
            parts.append(nuts3[nuts3['city'] == city])
    if not parts:
        return pd.DataFrame(columns=['city', 'year', 'population', 'pop_scope'])
    return pd.concat(parts, ignore_index=True)[['city', 'year', 'population', 'pop_scope']]
