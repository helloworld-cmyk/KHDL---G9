import concurrent.futures
import shutil
import subprocess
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


def _fetch_range_bytes(url, start, end, headers, retries=4, timeout=(10, 45)):
    last_err = None
    expected = end - start + 1
    req_headers = {**headers, 'Range': f'bytes={start}-{end}'}
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=req_headers, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                last_err = requests.HTTPError(f'{resp.status_code} for {url}')
            elif resp.status_code in (200, 206):
                data = resp.content[start:end + 1] if resp.status_code == 200 else resp.content
                if len(data) == expected:
                    return data
                last_err = OSError(f'short range read: {len(data)}/{expected}')
            else:
                resp.raise_for_status()
        except (requests.RequestException, OSError) as exc:
            last_err = exc
        if attempt < retries:
            time.sleep(min(2 ** attempt, 10))
    raise RuntimeError(f'Range fetch failed [{start}-{end}] for {url}: {last_err}')


def download_file(url, dest_path, *, timeout=180, retries=3, headers=None):
    """Download a binary file using parallel 256 KB Range requests when supported, else stream/curl."""
    dest_path = Path(dest_path)
    req_headers = {'User-Agent': USER_AGENT, **(headers or {})}

    # Probe Range support for files > 512 KB: multi-stream Range avoids per-connection throttling
    # on GOV.UK / ONS CDNs (which cap single streams around ~20 KB/s in our environment).
    try:
        head = requests.head(url, allow_redirects=True, headers=req_headers, timeout=(10, 20))
        if head.ok:
            size = int(head.headers.get('Content-Length') or 0)
            accept_ranges = str(head.headers.get('Accept-Ranges') or '').lower()
            if accept_ranges == 'bytes' and size > 524288:
                final_url = head.url or url
                chunk_size = 262144
                ranges = [(off, min(off + chunk_size - 1, size - 1)) for off in range(0, size, chunk_size)]
                chunks = [None] * len(ranges)

                def _job(item):
                    idx, s, e = item
                    return idx, _fetch_range_bytes(final_url, s, e, req_headers)

                with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
                    for idx, data in pool.map(_job, [(i, s, e) for i, (s, e) in enumerate(ranges)]):
                        chunks[idx] = data
                with dest_path.open('wb') as handle:
                    for block in chunks:
                        handle.write(block)
                return dest_path
    except Exception:
        pass

    last_err = None
    curl_bin = shutil.which('curl.exe') or shutil.which('curl')
    req_attempts = 1 if curl_bin else retries
    req_timeout = (10, min(30, timeout)) if curl_bin else timeout
    for attempt in range(req_attempts):
        try:
            with requests.get(url, stream=True, timeout=req_timeout, headers=req_headers) as resp:
                resp.raise_for_status()
                with dest_path.open('wb') as handle:
                    for chunk in resp.iter_content(chunk_size=1 << 16):
                        if chunk:
                            handle.write(chunk)
            return dest_path
        except (requests.RequestException, OSError) as exc:
            last_err = exc
            if attempt + 1 < req_attempts:
                time.sleep(2 ** attempt)
    cmd = [curl_bin or 'curl', '-sSL', '--connect-timeout', '15', '--retry', str(retries), '--max-time', str(timeout)]
    if req_headers.get('User-Agent'):
        cmd += ['-A', str(req_headers['User-Agent'])]
    cmd += ['-o', str(dest_path), url]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode == 0 and dest_path.is_file() and dest_path.stat().st_size > 0:
        return dest_path
    raise RuntimeError(f'Failed to download {url}: {last_err}; curl rc={res.returncode} {res.stderr}')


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
