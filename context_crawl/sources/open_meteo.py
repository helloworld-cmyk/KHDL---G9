import json
import re
import time

import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, request

ID = 'd7_open_meteo'
PATH = 'weather'
NAME = 'Open-Meteo Historical Weather API (ERA5 reanalysis), daily, at the city coordinates of cities_metadata.csv'
VERSION = 'archive-api v1, best_match'
LICENSE = 'CC BY 4.0 (Open-Meteo; ERA5 Copernicus)'
SOURCE_URL = 'https://archive-api.open-meteo.com/v1/archive'
DAILY = ['precipitation_sum', 'snowfall_sum', 'temperature_2m_mean']
RAIN_DAY_MM = 1.0
SNOW_DAY_CM = 1.0
MIN_DAYS = 360
PAUSE_S = 1.0


def slug(city):
    return re.sub(r'[^a-z0-9]+', '_', city.lower()).strip('_')


def fetch(dest, cities):
    for i, row in enumerate(cities.itertuples()):
        if i:
            time.sleep(PAUSE_S)
        params = {'latitude': round(row.lat, 4), 'longitude': round(row.lon, 4),
                  'start_date': f'{FIRST_YEAR}-01-01', 'end_date': f'{LAST_YEAR}-12-31',
                  'daily': ','.join(DAILY), 'timezone': 'auto'}
        data = request(SOURCE_URL, params=params, timeout=180).json()
        data.pop('generationtime_ms', None)  # differs on every call
        data['city'] = row.city
        (dest / f'{slug(row.city)}.json').write_text(json.dumps(data, sort_keys=True), encoding='utf-8')


def to_city_year(snapshot, cities):
    parts = []
    for city in cities['city']:
        path = snapshot / f'{slug(city)}.json'
        if not path.exists():
            continue
        daily = pd.DataFrame(json.loads(path.read_text(encoding='utf-8'))['daily'])
        daily['year'] = pd.to_datetime(daily['time']).dt.year
        grouped = daily.groupby('year')
        yearly = pd.DataFrame({
            'rain_days_1mm': grouped['precipitation_sum'].apply(lambda s: (s >= RAIN_DAY_MM).sum()),
            'snow_days': grouped['snowfall_sum'].apply(lambda s: (s >= SNOW_DAY_CM).sum()),
            'temp_mean_c': grouped['temperature_2m_mean'].mean().round(2),
        })
        complete = grouped[DAILY].count().min(axis=1) >= MIN_DAYS
        yearly = yearly.where(complete, axis=0).reset_index()
        parts.append(yearly.assign(city=city))
    if not parts:
        return pd.DataFrame(columns=['city', 'year'])
    return pd.concat(parts, ignore_index=True)
