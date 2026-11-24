import json

import pandas as pd

from ..common import FIRST_YEAR, jsonstat_frame, only_file, request

ID = 'd3_eurostat_fx'
PATH = 'fuel/fx'
NAME = 'Eurostat ert_bil_eur_a: euro exchange rates, annual average'
VERSION = 'ert_bil_eur_a'
LICENSE = 'CC BY 4.0 (Eurostat copyright notice)'
SOURCE_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ert_bil_eur_a'
FILE = 'ert_bil_eur_a.json'


def fetch(dest, cities):
    currencies = sorted(set(cities['currency']) - {'EUR'})
    params = [('format', 'JSON'), ('lang', 'EN'), ('statinfo', 'AVG'), ('sinceTimePeriod', str(FIRST_YEAR - 1))]
    params += [('currency', c) for c in currencies]
    data = request(SOURCE_URL, params=params).json()
    (dest / FILE).write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1), encoding='utf-8')
    return {'version': f"ert_bil_eur_a, updated {data.get('updated', 'unknown')}"}


def to_city_year(snapshot, cities):
    data = json.loads(only_file(snapshot, FILE).read_text(encoding='utf-8'))
    long = jsonstat_frame(data)
    rates = long.rename(columns={'time': 'year', 'value': 'fx_per_eur'})[['currency', 'year', 'fx_per_eur']]
    rates['year'] = rates['year'].astype(int)
    years = sorted(rates['year'].unique())
    euro = pd.DataFrame({'currency': 'EUR', 'year': years, 'fx_per_eur': 1.0})
    rates = pd.concat([rates, euro], ignore_index=True)
    return cities[['city', 'currency']].merge(rates, on='currency').drop(columns='currency')
