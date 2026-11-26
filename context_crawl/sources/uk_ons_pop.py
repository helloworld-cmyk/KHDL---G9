"""UK D1b source: ONS Mid-Year Population Estimates via Nomis API (NM_2002_1)."""

import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, only_file, request

ID = 'd1b_ons_pop'
PATH = 'uk/ons_pop'
NAME = 'ONS Mid-Year Population Estimates (Nomis NM_2002_1)'
VERSION = 'NM_2002_1 (1991-2025)'
LICENSE = 'Open Government Licence v3.0'
SOURCE_URL = 'https://www.nomisweb.co.uk/api/v01/dataset/NM_2002_1.data.csv'
FILE = 'nomis_nm_2002_1.csv'


def fetch(dest, cities):
    uk_lads = sorted(cities.loc[cities['geo'] == 'UK', 'uk_lad'].dropna().unique())
    params = {
        'geography': ','.join(uk_lads),
        'gender': '0',
        'c_age': '200',
        'measures': '20100',
        'select': 'DATE_NAME,GEOGRAPHY_NAME,GEOGRAPHY_CODE,OBS_VALUE',
    }
    resp = request(SOURCE_URL, params=params)
    (dest / FILE).write_text(resp.text, encoding='utf-8')
    return {'version': VERSION}


def to_city_year(snapshot, cities):
    uk = cities[cities['geo'] == 'UK'][['city', 'uk_lad']].dropna(subset=['uk_lad']).copy()
    frame = pd.read_csv(only_file(snapshot, FILE), encoding='utf-8')
    frame = frame.rename(
        columns={'DATE_NAME': 'year', 'GEOGRAPHY_CODE': 'uk_lad', 'OBS_VALUE': 'population'}
    )
    frame['year'] = pd.to_numeric(frame['year'], errors='coerce')
    frame['population'] = pd.to_numeric(frame['population'], errors='coerce')
    frame = frame.dropna(subset=['year', 'population']).copy()
    frame['year'] = frame['year'].astype(int)
    frame = frame[frame['year'].between(FIRST_YEAR, LAST_YEAR)]

    merged = uk.merge(frame[['uk_lad', 'year', 'population']], on='uk_lad')
    # London uses Greater London Region E12000007 (scope='city', per LO-2.2).
    merged['pop_scope'] = merged['city'].map(lambda c: 'city' if c == 'London' else 'uk_lad')
    return merged[['city', 'year', 'population', 'pop_scope']].drop_duplicates(['city', 'year'])
