import csv
import io
import json

import pandas as pd

from ..common import FIRST_YEAR, jsonstat_frame, only_file, per_city, request

ID = 'd3_hicp'
PATH = 'fuel/hicp'
NAME = 'Eurostat prc_hicp_aind (HICP all items, annual average, 2015 = 100); ONS CPI D7BT for the UK'
VERSION = 'prc_hicp_aind CP00 INX_A_AVG; ONS MM23 D7BT'
LICENSE = 'CC BY 4.0 (Eurostat); Open Government Licence v3.0 (ONS)'
SOURCE_URL = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_aind'
ONS_URL = 'https://www.ons.gov.uk/generator?format=csv&uri=/economy/inflationandpriceindices/timeseries/d7bt/mm23'
EUROSTAT_FILE = 'prc_hicp_aind.json'
ONS_FILE = 'ons_cpi_d7bt.csv'
# Eurostat stops the UK HICP after 2019; ONS CPI is the same index (2015 = 100).
ONS_GEO = 'UK'


def fetch(dest, cities):
    geos = sorted(set(cities['geo']) - {ONS_GEO})
    params = [('format', 'JSON'), ('lang', 'EN'), ('coicop', 'CP00'), ('unit', 'INX_A_AVG'),
              ('sinceTimePeriod', str(FIRST_YEAR - 1))] + [('geo', g) for g in geos]
    data = request(SOURCE_URL, params=params).json()
    (dest / EUROSTAT_FILE).write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1),
                                      encoding='utf-8')
    if ONS_GEO in set(cities['geo']):
        (dest / ONS_FILE).write_bytes(request(ONS_URL, headers={'User-Agent': 'Mozilla/5.0'}).content)
    return {'version': f"{VERSION}; Eurostat updated {data.get('updated', 'unknown')}"}


def read_ons(path):
    rows = []
    for row in csv.reader(io.StringIO(path.read_text(encoding='utf-8-sig'))):
        if len(row) == 2 and row[0].isdigit() and len(row[0]) == 4:
            rows.append((int(row[0]), float(row[1])))
    return pd.DataFrame(rows, columns=['year', 'hicp']).assign(geo=ONS_GEO)


def to_city_year(snapshot, cities):
    data = json.loads(only_file(snapshot, EUROSTAT_FILE).read_text(encoding='utf-8'))
    long = jsonstat_frame(data).rename(columns={'time': 'year', 'value': 'hicp'})
    long = long[long['geo'] != ONS_GEO][['geo', 'year', 'hicp']]
    long['year'] = long['year'].astype(int)
    ons = snapshot / ONS_FILE
    if ons.exists():
        long = pd.concat([long, read_ons(ons)], ignore_index=True)
    return per_city(cities, long, 'geo')
