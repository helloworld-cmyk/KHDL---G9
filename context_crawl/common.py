import time
from itertools import product
from pathlib import Path

import pandas as pd
import requests

FIRST_YEAR = 2015
LAST_YEAR = 2025
YEARS = range(FIRST_YEAR, LAST_YEAR + 1)

USER_AGENT = 'context_crawl/1.0'

# country name in cities_metadata.csv -> (Eurostat geo code, currency)
COUNTRIES = {
    'Austria': ('AT', 'EUR'),
    'Czechia': ('CZ', 'CZK'),
    'Denmark': ('DK', 'DKK'),
    'Finland': ('FI', 'EUR'),
    'France': ('FR', 'EUR'),
    'Germany': ('DE', 'EUR'),
    'Ireland': ('IE', 'EUR'),
    'Italy': ('IT', 'EUR'),
    'Luxembourg': ('LU', 'EUR'),
    'Netherlands': ('NL', 'EUR'),
    'Norway': ('NO', 'NOK'),
    'Portugal': ('PT', 'EUR'),
    'Spain': ('ES', 'EUR'),
    'Sweden': ('SE', 'SEK'),
    'Switzerland': ('CH', 'CHF'),
    'United Kingdom': ('UK', 'GBP'),
}


def request(url, *, method='GET', params=None, json=None, timeout=120, retries=4, headers=None):
    headers = {'User-Agent': USER_AGENT, **(headers or {})}
    error = None
    for attempt in range(retries + 1):
        try:
            response = requests.request(method, url, params=params, json=json, timeout=timeout, headers=headers)
            if response.status_code == 429 or response.status_code >= 500:
                error = requests.HTTPError(f'{response.status_code} for {response.url}')
                wait = 65 if response.status_code == 429 else 2 ** attempt
            else:
                response.raise_for_status()
                return response
        except (requests.ConnectionError, requests.Timeout) as exc:
            error, wait = exc, 2 ** attempt
        if attempt < retries:
            time.sleep(wait)
    raise error


def load_cities(cities_csv, codes_csv):
    meta = pd.read_csv(cities_csv, usecols=['city_name', 'country', 'lat', 'lon'])
    meta = meta.rename(columns={'city_name': 'city'})
    codes = pd.read_csv(codes_csv, dtype=str, keep_default_na=False)
    codes = codes[['city', 'country', 'nuts2', 'nuts3', 'uk_lad', 'uk_itl3']].replace('', None)
    cities = codes.merge(meta, on=['city', 'country'], how='outer', indicator=True)
    unmatched = cities.loc[cities['_merge'] != 'both', 'city'].tolist()
    if unmatched:
        raise ValueError(f'Cities not in both {cities_csv} and {codes_csv}: {unmatched}')
    unknown = sorted(set(cities['country']) - set(COUNTRIES))
    if unknown:
        raise ValueError(f'No country code for {unknown}')
    cities['geo'] = cities['country'].map(lambda c: COUNTRIES[c][0])
    cities['currency'] = cities['country'].map(lambda c: COUNTRIES[c][1])
    return cities.drop(columns='_merge').sort_values('city').reset_index(drop=True)


def per_city(cities, frame, key):
    """Spread a table keyed by country `key` (geo or currency) onto every city of that key."""
    return cities[['city', key]].merge(frame, on=key).drop(columns=key)


def jsonstat_frame(data):
    """Flatten a JSON-stat 2.0 dataset (Eurostat, SSB) into a long DataFrame with a `value` column."""
    ids, sizes = data['id'], data['size']
    codes = []
    for dim in ids:
        index = data['dimension'][dim]['category']['index']
        if isinstance(index, dict):
            index = [code for code, _ in sorted(index.items(), key=lambda item: item[1])]
        codes.append(index)
    values = data['value']
    if isinstance(values, list):
        values = {i: v for i, v in enumerate(values) if v is not None}
    else:
        values = {int(i): v for i, v in values.items() if v is not None}
    strides = [1] * len(sizes)
    for i in range(len(sizes) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    rows = []
    for position, value in values.items():
        row = [codes[d][(position // strides[d]) % sizes[d]] for d in range(len(ids))]
        rows.append(row + [value])
    return pd.DataFrame(rows, columns=list(ids) + ['value'])


def annual_mean(frame, date_column, value_columns, min_obs):
    """Mean by calendar year; a year with fewer than `min_obs` observations stays empty."""
    frame = frame.assign(year=pd.to_datetime(frame[date_column]).dt.year)
    grouped = frame.groupby('year')[value_columns]
    means = grouped.mean()
    counts = grouped.count()
    return means.where(counts >= min_obs).reset_index()


def years_frame(cities):
    return pd.DataFrame(list(product(cities['city'], YEARS)), columns=['city', 'year'])


def only_file(snapshot, pattern):
    files = sorted(Path(snapshot).glob(pattern))
    if len(files) != 1:
        raise ValueError(f'Expected one {pattern} in {snapshot}, found {len(files)}')
    return files[0]
