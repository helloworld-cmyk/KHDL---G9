import pandas as pd

from ..common import only_file, per_city, request

ID = 'd3_bfs'
PATH = 'fuel/bfs'
NAME = 'Swiss FSO (BFS), LIK average prices for energy and fuel, monthly (su-d-05.02.91)'
VERSION = 'su-d-05.02.91'
LICENSE = 'Open use, source must be cited (opendata.swiss OPEN-BY)'
SOURCE_URL = 'https://www.bfs.admin.ch/asset/de/su-d-05.02.91'
DAM_API = 'https://dam-api.bfs.admin.ch/hub/api/dam/assets'
ORDER_NR = 'su-d-05.02.91'
FILE = 'su-d-05.02.91.xlsx'
PETROL, DIESEL = 'Bleifrei 95', 'Diesel'
MIN_MONTHS = 10


def fetch(dest, cities):
    assets = request(DAM_API, params={'orderNr': ORDER_NR, 'limit': 10}).json()['data']
    current = [a for a in assets if a['bfs']['lifecycle']['code'] == 'CURRENT']
    if not current:
        raise ValueError(f'no current BFS asset {ORDER_NR}')
    asset = current[0]
    master = next(l['href'] for l in asset['links'] if l.get('rel') == 'master')
    response = request(master, timeout=300)
    if not response.content.startswith(b'PK'):
        raise ValueError(f'not an xlsx file: {master}')
    (dest / FILE).write_bytes(response.content)
    return {'version': f"{ORDER_NR}, asset {asset['ids']['damId']}, published {asset['bfs'].get('embargo')}",
            'source_url': master}


def read_monthly(path):
    sheet = pd.read_excel(path, sheet_name=0, header=None)
    for row in range(min(len(sheet), 20)):
        labels = sheet.iloc[row].astype(str).str.strip()
        petrol = labels[labels.str.startswith(PETROL)].index
        diesel = labels[labels.str.startswith(DIESEL)].index
        if len(petrol) and len(diesel):
            break
    else:
        raise ValueError(f'no {PETROL!r} and {DIESEL!r} header in {path}')
    monthly = sheet.iloc[row + 1:, [0, petrol[0], diesel[0]]]
    monthly.columns = ['date', 'petrol_price', 'diesel_price']
    monthly['date'] = pd.to_datetime(monthly['date'], errors='coerce')
    monthly = monthly.dropna(subset=['date'])
    monthly[['petrol_price', 'diesel_price']] = monthly[['petrol_price', 'diesel_price']].apply(
        pd.to_numeric, errors='coerce')
    return monthly


def to_city_year(snapshot, cities):
    monthly = read_monthly(only_file(snapshot, FILE))
    monthly['year'] = monthly['date'].dt.year
    grouped = monthly.groupby('year')[['petrol_price', 'diesel_price']]
    yearly = grouped.mean().where(grouped.count() >= MIN_MONTHS).reset_index()
    yearly = yearly.assign(geo='CH', price_currency='CHF')
    return per_city(cities, yearly, 'geo')
