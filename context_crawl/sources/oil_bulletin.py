import re
from urllib.parse import unquote, urljoin

import pandas as pd

from ..common import annual_mean, only_file, per_city, request

ID = 'd3_oil_bulletin'
PATH = 'fuel/oil_bulletin'
NAME = 'European Commission, Weekly Oil Bulletin, prices with taxes (history)'
VERSION = 'Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx'
LICENSE = 'European Commission reuse policy (Decision 2011/833/EU), CC BY 4.0'
SOURCE_URL = 'https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en'
FALLBACK_URL = ('https://energy.ec.europa.eu/document/download/906e60ca-8b6a-44e7-8589-652854d2fd3f_en'
                '?filename=Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx')
FILE = 'prices_history.xlsx'
SHEET = 'Prices with taxes'
MIN_WEEKS = 40
# Oil Bulletin UK series stops in 2020; the UK comes from DESNZ.
SKIP_GEO = {'UK'}
BROWSER = {'User-Agent': 'Mozilla/5.0'}


def find_url():
    page = request(SOURCE_URL, headers=BROWSER).text
    for href in re.findall(r'href="([^"]+)"', page):
        if 'Prices_History' in unquote(href) and '.xlsx' in href:
            return urljoin(SOURCE_URL, href.replace('&amp;', '&'))
    return FALLBACK_URL


def fetch(dest, cities):
    url = find_url()
    response = request(url, headers=BROWSER, timeout=300)
    if not response.content.startswith(b'PK'):
        raise ValueError(f'not an xlsx file: {url}')
    (dest / FILE).write_bytes(response.content)
    return {'source_url': url}


def read_weekly(path):
    frame = pd.read_excel(path, sheet_name=SHEET, header=0, skiprows=[1, 2])
    frame = frame.rename(columns={frame.columns[0]: 'date'})
    frame['date'] = pd.to_datetime(frame['date'], errors='coerce')
    return frame.dropna(subset=['date'])


def to_city_year(snapshot, cities):
    weekly = read_weekly(only_file(snapshot, FILE))
    parts = []
    for geo in sorted(set(cities['geo']) - SKIP_GEO):
        petrol, diesel = f'{geo}_price_with_tax_euro95', f'{geo}_price_with_tax_diesel'
        if petrol not in weekly or diesel not in weekly:
            continue
        prices = weekly[['date', petrol, diesel]].rename(columns={petrol: 'petrol_price', diesel: 'diesel_price'})
        prices[['petrol_price', 'diesel_price']] = prices[['petrol_price', 'diesel_price']].apply(
            pd.to_numeric, errors='coerce') / 1000  # EUR per 1000 l -> EUR per l
        yearly = annual_mean(prices, 'date', ['petrol_price', 'diesel_price'], MIN_WEEKS)
        parts.append(yearly.assign(geo=geo))
    if not parts:
        return pd.DataFrame(columns=['city', 'year'])
    frame = pd.concat(parts, ignore_index=True).assign(price_currency='EUR')
    return per_city(cities, frame, 'geo')
