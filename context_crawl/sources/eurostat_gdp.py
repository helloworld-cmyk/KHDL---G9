"""Eurostat D5 source: regional GDP at NUTS3 (nama_10r_3gdp)."""

import json

import numpy as np
import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, jsonstat_frame, only_file, request

ID = 'd5_eurostat_gdp'
PATH = 'eurostat/gdp'
NAME = 'Eurostat nama_10r_3gdp (Regional GDP by NUTS3, MIO_EUR and EUR_HAB)'
VERSION = 'nama_10r_3gdp'
LICENSE = 'CC BY 4.0 (Eurostat)'
SOURCE_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/nama_10r_3gdp'
NUTS3_POP_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_r_pjanaggr3'
FILE = 'nama_10r_3gdp.json'
CH_POP_FILE = 'ch_nuts3_pop.json'

# nama_10r_3gdp adopts NUTS 2024 codes (NL32B, PT1A0); prefer latest codes first
NUTS3_ALIASES = {
    'NL329': ('NL32B', 'NL329'),
    'PT170': ('PT1A0', 'PT170'),
    'NO081': ('NO081', 'NO011'),
}
SWISS_NUTS3 = ('CH013', 'CH040')


def fetch(dest, cities):
    non_uk = cities[cities['geo'] != 'UK']
    nuts3_codes = set()
    for code in non_uk['nuts3'].dropna():
        nuts3_codes.update(NUTS3_ALIASES.get(code, (code,)))
    params = [
        ('format', 'JSON'),
        ('lang', 'EN'),
        ('unit', 'MIO_EUR'),
        ('unit', 'EUR_HAB'),
        ('sinceTimePeriod', str(FIRST_YEAR)),
    ] + [('geo', g) for g in sorted(nuts3_codes)]
    gdp_data = request(SOURCE_URL, params=params).json()
    (dest / FILE).write_text(
        json.dumps(gdp_data, ensure_ascii=False, sort_keys=True, indent=1),
        encoding='utf-8',
    )

    # Swiss cantons in nama_10r_3gdp report MIO_EUR without EUR_HAB; fetch matching
    # canton-level NUTS3 population so GDP per capita uses the exact same boundary.
    ch_codes = sorted(set(non_uk['nuts3'].dropna()) & set(SWISS_NUTS3))
    if ch_codes:
        p_ch = [
            ('format', 'JSON'),
            ('lang', 'EN'),
            ('sex', 'T'),
            ('age', 'TOTAL'),
            ('sinceTimePeriod', str(FIRST_YEAR)),
        ] + [('geo', g) for g in ch_codes]
        ch_pop = request(NUTS3_POP_URL, params=p_ch).json()
        (dest / CH_POP_FILE).write_text(
            json.dumps(ch_pop, ensure_ascii=False, sort_keys=True, indent=1),
            encoding='utf-8',
        )
    return {'version': f"nama_10r_3gdp {gdp_data.get('updated', 'unknown')}"}


def to_city_year(snapshot, cities):
    non_uk = cities[cities['geo'] != 'UK'][['city', 'nuts3']].copy()
    gdp_data = json.loads(only_file(snapshot, FILE).read_text(encoding='utf-8'))
    long = jsonstat_frame(gdp_data)
    if long.empty:
        return pd.DataFrame(columns=['city', 'year', 'gdp_meur', 'gdp_eur_hab_nominal', 'gdp_scope'])

    long['year'] = pd.to_numeric(long['time'], errors='coerce')
    long = long.dropna(subset=['year', 'value']).copy()
    long['year'] = long['year'].astype(int)
    long = long[long['year'].between(FIRST_YEAR, LAST_YEAR)]

    wide = long.pivot_table(index=['geo', 'year'], columns='unit', values='value', aggfunc='first').reset_index()
    wide = wide.rename(columns={'MIO_EUR': 'gdp_meur', 'EUR_HAB': 'gdp_eur_hab_nominal'})
    for col in ('gdp_meur', 'gdp_eur_hab_nominal'):
        if col not in wide.columns:
            wide[col] = np.nan

    ch_path = snapshot / CH_POP_FILE
    if ch_path.exists():
        ch_long = jsonstat_frame(json.loads(ch_path.read_text(encoding='utf-8')))
        ch_long['year'] = pd.to_numeric(ch_long['time'], errors='coerce')
        ch_long = ch_long.dropna(subset=['year', 'value']).copy()
        ch_long['year'] = ch_long['year'].astype(int)
        ch_long = ch_long.rename(columns={'value': '_nuts3_pop'})[['geo', 'year', '_nuts3_pop']]
        wide = wide.merge(ch_long, on=['geo', 'year'], how='left')
        fill_mask = wide['gdp_eur_hab_nominal'].isna() & wide['gdp_meur'].notna() & (wide['_nuts3_pop'] > 0)
        wide.loc[fill_mask, 'gdp_eur_hab_nominal'] = (
            wide.loc[fill_mask, 'gdp_meur'] * 1e6 / wide.loc[fill_mask, '_nuts3_pop']
        )

    rows = []
    for _, crow in non_uk.iterrows():
        n3 = crow['nuts3']
        if not n3:
            continue
        aliases = NUTS3_ALIASES.get(n3, (n3,))
        frames = []
        for rank, alias in enumerate(aliases):
            sub = wide[wide['geo'] == alias].copy()
            if not sub.empty:
                sub['_rank'] = rank
                sub['city'] = crow['city']
                frames.append(sub)
        if frames:
            comb = pd.concat(frames, ignore_index=True).sort_values(['year', '_rank'])
            comb = comb.drop_duplicates(['city', 'year'], keep='first')
            comb['gdp_scope'] = 'nuts3'
            rows.append(comb[['city', 'year', 'gdp_meur', 'gdp_eur_hab_nominal', 'gdp_scope']])

    if not rows:
        return pd.DataFrame(columns=['city', 'year', 'gdp_meur', 'gdp_eur_hab_nominal', 'gdp_scope'])
    return pd.concat(rows, ignore_index=True)
