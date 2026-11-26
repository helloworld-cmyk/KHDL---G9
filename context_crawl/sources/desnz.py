from pathlib import PurePosixPath
from urllib.parse import urlsplit

import pandas as pd

from ..common import annual_mean, per_city, request

ID = 'd3_desnz'
PATH = 'fuel/desnz'
NAME = 'DESNZ, Weekly road fuel prices (UK pump prices, pence per litre)'
VERSION = 'weekly CSV'
LICENSE = 'Open Government Licence v3.0'
SOURCE_URL = 'https://www.gov.uk/government/statistics/weekly-road-fuel-prices'
CONTENT_API = 'https://www.gov.uk/api/content/government/statistics/weekly-road-fuel-prices'
MIN_WEEKS = 40


def fetch(dest, cities):
    content = request(CONTENT_API).json()
    attachments = [a for a in content['details'].get('attachments', [])
                   if '(CSV)' in (a.get('title') or '') and a.get('url', '').endswith('.csv')]
    if not attachments:
        raise ValueError('no CSV attachment on the DESNZ page')
    for attachment in attachments:
        name = PurePosixPath(urlsplit(attachment['url']).path).name
        (dest / name).write_bytes(request(attachment['url']).content)
    return {'version': content.get('public_updated_at', VERSION)}


def read_weekly(snapshot):
    parts = []
    for path in sorted(snapshot.glob('*.csv')):
        frame = pd.read_csv(path, encoding='utf-8-sig')
        frame = frame.iloc[:, :3]
        frame.columns = ['date', 'petrol_price', 'diesel_price']
        parts.append(frame)
    if not parts:
        raise ValueError(f'no CSV in {snapshot}')
    weekly = pd.concat(parts, ignore_index=True)
    weekly['date'] = pd.to_datetime(weekly['date'], format='%d/%m/%Y', errors='coerce')
    weekly = weekly.dropna(subset=['date']).drop_duplicates('date', keep='last')
    weekly[['petrol_price', 'diesel_price']] = weekly[['petrol_price', 'diesel_price']].apply(
        pd.to_numeric, errors='coerce') / 100  # pence -> GBP
    return weekly


def to_city_year(snapshot, cities):
    yearly = annual_mean(read_weekly(snapshot), 'date', ['petrol_price', 'diesel_price'], MIN_WEEKS)
    yearly = yearly.assign(geo='UK', price_currency='GBP')
    return per_city(cities, yearly, 'geo')
