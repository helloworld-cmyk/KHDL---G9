import json

import pandas as pd

from ..common import jsonstat_frame, only_file, per_city, request

ID = 'd3_ssb'
PATH = 'fuel/ssb'
NAME = 'Statistics Norway (SSB), table 09654: prices on engine fuel, NOK per litre, monthly'
VERSION = 'table 09654'
LICENSE = 'CC BY 4.0'
SOURCE_URL = 'https://data.ssb.no/api/v0/en/table/09654'
FILE = 'table_09654.json'
PETROL, DIESEL = '031', '035'
MIN_MONTHS = 10


def fetch(dest, cities):
    query = {
        'query': [
            {'code': 'PetroleumProd', 'selection': {'filter': 'item', 'values': [PETROL, DIESEL]}},
            {'code': 'Tid', 'selection': {'filter': 'all', 'values': ['*']}},
        ],
        'response': {'format': 'json-stat2'},
    }
    data = request(SOURCE_URL, method='POST', json=query).json()
    (dest / FILE).write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1), encoding='utf-8')
    return {'version': f"table 09654, updated {data.get('updated', 'unknown')}"}


def to_city_year(snapshot, cities):
    data = json.loads(only_file(snapshot, FILE).read_text(encoding='utf-8'))
    long = jsonstat_frame(data)
    long['date'] = pd.to_datetime(long['Tid'], format='%YM%m')
    wide = long.pivot_table(index='date', columns='PetroleumProd', values='value').reset_index()
    wide = wide.rename(columns={PETROL: 'petrol_price', DIESEL: 'diesel_price'})
    wide['year'] = wide['date'].dt.year
    grouped = wide.groupby('year')[['petrol_price', 'diesel_price']]
    yearly = grouped.mean().where(grouped.count() >= MIN_MONTHS).reset_index()
    yearly = yearly.assign(geo='NO', price_currency='NOK')
    return per_city(cities, yearly, 'geo')
