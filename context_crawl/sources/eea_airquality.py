"""EEA D6 source: annual NO2 & PM2.5 station statistics from EEA E1a/E2a Parquet API.

Notice on transport:
    During Chặng 2 (Nov 2026), EEA Discomap/Discodata/SDI services returned 502/timeouts
    due to temporary EEA cyberattack precautions, while the Azure API
    (``eeadmz1-downloads-api-appservice.azurewebsites.net``) and Azure Blob storage remained
    online with heavy single-stream throttling (~8-20 KB/s) but HTTP 206 Range support.
    We therefore query ``/ParquetFile/urls``, download ``metadata.csv`` via parallel 256 KB
    HTTP 206 chunks (cached by ETag), and stream-read only the 4 required columns of post-2015
    row groups from each matching traffic/urban-background Parquet blob.
"""

from __future__ import annotations

import calendar
import concurrent.futures
import hashlib
import io
import json
import math
import sys
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import requests

from ..common import FIRST_YEAR, LAST_YEAR, USER_AGENT, download_file, request

ID = 'd6_eea_airquality'
PATH = 'airquality/eea'
NAME = 'EEA Air Quality Download Service (E1a verified + E2a UTD, NO2 & PM2.5)'
VERSION = 'EEA Parquet API v1 (E1a=2, E2a=1)'
LICENSE = 'CC BY 4.0 (European Environment Agency)'
SOURCE_URL = 'https://eeadmz1-downloads-api-appservice.azurewebsites.net'
PARQUET_URLS_API = f'{SOURCE_URL}/ParquetFile/urls'
# Note: ereporting.blob.core.windows.net/downloadservice/metadata.csv holds legacy AirBase rows
# (all Longitude/Latitude='nan'), while discomap.eea.europa.eu returned 502 during EEA outages.
# Try Discomap Dataflow D first (timeout=15) and fall back to CRAN EEAaq's Dataflow D snapshot.
DISCOMAP_META_URL = 'https://discomap.eea.europa.eu/App/AQViewer/download?fqn=Airquality_Dissem.b2g.measurements&f=csv'
FALLBACK_META_ZIP_URL = 'https://raw.githubusercontent.com/PaoloMaranzano/EEAaq_R/main/archive/EEAaq-v0/EEAaq/data-raw/stations.zip'

STATIONS_META_FILE = 'stations_metadata.csv'
ANNUAL_FILE = 'eea_annual_stations.csv'
MIN_DATA_CAPTURE_PCT = 75.0
CHUNK_SIZE = 262144  # 256 KB Range requests avoid Azure single-stream stalls
SPO_WORKERS = 32
URL_QUERY_WORKERS = 8
ALLOWED_VALIDITY = (1, 2, 3)

# Exact EEA city labels verified against POST /City across all 29 non-UK cities.
EEA_CITY_MAP = {
    'Amsterdam': ('NL', 'Greater Amsterdam'),
    'Barcelona': ('ES', 'Barcelona'),
    'Berlin': ('DE', 'Berlin'),
    'Bordeaux': ('FR', 'Bordeaux'),
    'Brno': ('CZ', 'Brno'),
    'Copenhagen': ('DK', 'København'),
    'Dublin': ('IE', 'Dublin'),
    'Geneva': ('CH', 'Genève (greater city)'),
    'Grenoble': ('FR', 'Grenoble'),
    'Hamburg': ('DE', 'Hamburg'),
    'Helsinki': ('FI', 'Helsinki / Helsingfors (greater city)'),
    'Lille': ('FR', 'Lille'),
    'Lisbon': ('PT', 'Lisboa (greater city)'),
    'Luxembourg': ('LU', 'Luxembourg'),
    'Lyon': ('FR', 'Lyon'),
    'Madrid': ('ES', 'Madrid'),
    'Malmo': ('SE', 'Malmö'),
    'Marseille': ('FR', 'Marseille'),
    'Milan': ('IT', 'Milano (greater city)'),
    'Montpellier': ('FR', 'Montpellier'),
    'Oslo': ('NO', 'Oslo'),
    'Paris': ('FR', 'Paris (greater city)'),
    'Rennes': ('FR', 'Rennes'),
    'Rouen': ('FR', 'Rouen'),
    'Stockholm': ('SE', 'Stockholm (greater city)'),
    'Toulouse': ('FR', 'Toulouse'),
    'Valencia': ('ES', 'Valencia'),
    'Vienna': ('AT', 'Wien'),
    'Zurich': ('CH', 'Zürich (greater city)'),
}

_THREAD_LOCAL = threading.local()


def _session() -> requests.Session:
    sess = getattr(_THREAD_LOCAL, 'session', None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({'User-Agent': USER_AGENT})
        _THREAD_LOCAL.session = sess
    return sess


def _download_range_chunk(
    url: str,
    start: int,
    end: int,
    *,
    retries: int = 5,
    timeout: tuple[int, int] = (10, 45),
) -> bytes:
    """Download an exact inclusive byte range [start, end] with retries."""
    last_err: Exception | None = None
    headers = {'Range': f'bytes={start}-{end}'}
    for attempt in range(retries + 1):
        try:
            resp = _session().get(url, headers=headers, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                last_err = requests.HTTPError(f'{resp.status_code} for {url}')
            elif resp.status_code in (200, 206):
                data = resp.content
                expected = end - start + 1
                if resp.status_code == 200:
                    data = data[start:end + 1]
                if len(data) == expected:
                    return data
                last_err = OSError(f'short range read: got {len(data)} of {expected} bytes')
            else:
                resp.raise_for_status()
        except (requests.RequestException, OSError) as exc:
            last_err = exc
        if attempt < retries:
            time.sleep(min(2 ** attempt, 16))
    raise RuntimeError(f'Range fetch failed [{start}-{end}] for {url}: {last_err}')


def _fetch_metadata_csv(cache_dir: Path) -> Path:
    """Fetch EEA Dataflow D station metadata CSV (Discomap with CRAN EEAaq fallback), cached."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    csv_path = cache_dir / 'stations.csv'
    if csv_path.is_file() and csv_path.stat().st_size > 1_000_000:
        return csv_path

    zip_path = cache_dir / 'stations.zip'
    try:
        resp = requests.get(DISCOMAP_META_URL, timeout=15, headers={'User-Agent': USER_AGENT})
        if resp.ok and resp.content.startswith(b'PK'):
            zip_path.write_bytes(resp.content)
        else:
            zip_path.unlink(missing_ok=True)
    except requests.RequestException:
        zip_path.unlink(missing_ok=True)

    if not zip_path.is_file():
        print('EEA metadata: using CRAN EEAaq Dataflow D stations.zip fallback...',
              file=sys.stderr, flush=True)
        download_file(FALLBACK_META_ZIP_URL, zip_path, timeout=90)

    tmp_csv = cache_dir / '.stations.csv.tmp'
    with zipfile.ZipFile(zip_path) as zf:
        entry = next(n for n in zf.namelist() if n.lower().endswith('.csv'))
        with zf.open(entry) as src, tmp_csv.open('wb') as dst:
            dst.write(src.read())
    tmp_csv.replace(csv_path)
    return csv_path


class _HttpRangeFile(io.RawIOBase):
    """Seekable 256 KB block-cached reader over an HTTP Blob supporting Range 206."""

    def __init__(self, url: str, size: int) -> None:
        self.url = url
        self._size = size
        self._pos = 0
        self._blocks: dict[int, bytes] = {}
        # Pre-fetch tail up to 64 KB so Parquet Thrift footer reads require 1 HTTP request
        tail_size = min(65536, size)
        self._tail_start = size - tail_size
        self._tail = _download_range_chunk(url, self._tail_start, size - 1) if size > 0 else b''

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            target = offset
        elif whence == io.SEEK_CUR:
            target = self._pos + offset
        elif whence == io.SEEK_END:
            target = self._size + offset
        else:
            raise ValueError(f'Invalid whence: {whence}')
        self._pos = max(0, min(target, self._size))
        return self._pos

    def _get_block(self, block_idx: int) -> bytes:
        cached = self._blocks.get(block_idx)
        if cached is not None:
            return cached
        start = block_idx * CHUNK_SIZE
        end = min(start + CHUNK_SIZE - 1, self._size - 1)
        data = _download_range_chunk(self.url, start, end)
        self._blocks[block_idx] = data
        return data

    def read(self, size: int = -1) -> bytes:
        if self._pos >= self._size:
            return b''
        n = (self._size - self._pos) if size is None or size < 0 else min(size, self._size - self._pos)
        if n <= 0:
            return b''
        start = self._pos
        end = start + n  # exclusive
        if start >= self._tail_start:
            off = start - self._tail_start
            self._pos = end
            return self._tail[off:off + n]

        parts: list[bytes] = []
        cur = start
        while cur < end:
            b_idx = cur // CHUNK_SIZE
            b_start = b_idx * CHUNK_SIZE
            block = self._get_block(b_idx)
            in_off = cur - b_start
            take = min(end - cur, len(block) - in_off)
            if take <= 0:
                break
            parts.append(block[in_off:in_off + take])
            cur += take
        self._pos = cur
        return b''.join(parts)

    def readinto(self, buffer) -> int:
        data = self.read(len(buffer))
        n = len(data)
        buffer[:n] = data
        return n


def _classify_station(station_type: str, station_area: str) -> str | None:
    stype = station_type.strip().lower()
    sarea = station_area.strip().lower()
    if stype == 'traffic':
        return 'traffic'
    if stype == 'background' and sarea == 'urban':
        return 'urban_background'
    return None


def _list_city_parquet_urls(cities: pd.DataFrame) -> list[dict]:
    """Query EEA /ParquetFile/urls across mapped non-UK cities for NO2 & PM2.5 (E1a/E2a)."""
    targets = [
        (city, *EEA_CITY_MAP[city])
        for city in cities['city']
        if city in EEA_CITY_MAP
    ]
    queries = [
        (city, country, eea_city, pollutant, ds_code, ds_label)
        for city, country, eea_city in targets
        for pollutant in ('NO2', 'PM2.5')
        for ds_code, ds_label in ((2, 'E1a'), (1, 'E2a'))
    ]

    def _query(item: tuple) -> list[dict]:
        city, country, eea_city, pollutant, ds_code, ds_label = item
        body = {
            'countries': [country],
            'cities': [eea_city],
            'pollutants': [pollutant],
            'dataset': ds_code,
        }
        resp = request(PARQUET_URLS_API, method='POST', json=body, timeout=45)
        rows = []
        for raw_line in resp.text.lstrip('\ufeff').splitlines():
            url = raw_line.strip()
            if not url.startswith('http'):
                continue
            stem = unquote(Path(url.split('?', 1)[0]).stem).strip()
            rows.append({
                'city': city,
                'country': country,
                'pollutant': pollutant,
                'dataset': ds_label,
                'sampling_point_stem': stem,
                'url': url,
            })
        return rows

    results: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=URL_QUERY_WORKERS) as pool:
        for batch in pool.map(_query, queries):
            results.extend(batch)
    return results


def _load_matching_metadata(meta_csv: Path) -> pd.DataFrame:
    usecols = {
        'Air Quality Station EoI Code',
        'Sampling Point Id',
        'Air Pollutant',
        'Air Quality Station Type',
        'Air Quality Station Area',
        'Longitude',
        'Latitude',
    }
    df = pd.read_csv(
        meta_csv,
        usecols=lambda c: c in usecols,
        dtype=str,
        keep_default_na=False,
        encoding='utf-8',
        encoding_errors='replace',
    )
    df['mapped_type'] = [
        _classify_station(t, a)
        for t, a in zip(df['Air Quality Station Type'], df['Air Quality Station Area'])
    ]
    df = df[df['mapped_type'].notna()].copy()
    df['Longitude'] = pd.to_numeric(df['Longitude'], errors='coerce')
    df['Latitude'] = pd.to_numeric(df['Latitude'], errors='coerce')
    df = df[np.isfinite(df['Longitude']) & np.isfinite(df['Latitude'])].copy()
    # Vectorized assignment avoids pandas empty-DataFrame apply returning a 2D frame
    df['station_id'] = df['Air Quality Station EoI Code'].astype(str).str.strip()
    df['sampling_point_clean'] = df['Sampling Point Id'].astype(str).str.strip()
    return df[(df['station_id'] != '') & (df['sampling_point_clean'] != '')].copy()


def _row_group_may_overlap_window(pf: pq.ParquetFile, rg_idx: int) -> bool:
    meta = pf.metadata.row_group(rg_idx)
    start_col = None
    for c in range(meta.num_columns):
        if pf.schema.names[c] == 'Start':
            start_col = meta.column(c)
            break
    if start_col is None or not start_col.is_stats_set or not start_col.statistics.has_min_max:
        return True
    try:
        rg_min = pd.Timestamp(start_col.statistics.min)
        rg_max = pd.Timestamp(start_col.statistics.max)
        if rg_min.tzinfo is not None:
            rg_min = rg_min.tz_convert(None)
        if rg_max.tzinfo is not None:
            rg_max = rg_max.tz_convert(None)
        return rg_max >= pd.Timestamp(f'{FIRST_YEAR}-01-01') and rg_min <= pd.Timestamp(f'{LAST_YEAR}-12-31 23:59:59')
    except Exception:
        return True


def _head_with_retry(url: str, *, retries: int = 4, timeout: tuple[int, int] = (10, 30)):
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = _session().head(url, timeout=timeout)
            if resp.status_code == 404:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504):
                last_err = requests.HTTPError(f'{resp.status_code} for HEAD {url}')
            else:
                resp.raise_for_status()
                return resp
        except (requests.RequestException, OSError) as exc:
            last_err = exc
        if attempt < retries:
            time.sleep(min(2 ** attempt, 12))
    raise RuntimeError(f'HEAD failed for {url}: {last_err}')


def _aggregate_spo_parquet(url: str, spo_cache_dir: Path) -> list[dict]:
    """Fetch + aggregate annual mean & capture for 1 EEA SPO Parquet URL, ETag-cached."""
    head = _head_with_retry(url)
    if head.status_code == 404:
        return []
    size = int(head.headers.get('Content-Length') or 0)
    if size <= 0:
        return []
    etag = str(head.headers.get('ETag') or f'len:{size}').strip()

    key = hashlib.sha1(url.encode('utf-8')).hexdigest()
    cpath = spo_cache_dir / f'{key}.json'
    if cpath.is_file():
        try:
            cached = json.loads(cpath.read_text(encoding='utf-8'))
            if cached.get('etag') == etag and cached.get('url') == url:
                return cached.get('rows', [])
        except Exception:
            pass

    rf = _HttpRangeFile(url, size)
    pf = pq.ParquetFile(rf, pre_buffer=False)
    want_cols = [c for c in ('Start', 'Value', 'Validity', 'AggType') if c in pf.schema.names]
    parts = []
    for rg_i in range(pf.num_row_groups):
        if not _row_group_may_overlap_window(pf, rg_i):
            continue
        tbl = pf.read_row_group(rg_i, columns=want_cols)
        if tbl.num_rows > 0:
            parts.append(tbl.to_pandas())

    annual_rows: list[dict] = []
    if parts:
        df = pd.concat(parts, ignore_index=True)
        df['Start'] = pd.to_datetime(df['Start'], errors='coerce')
        df['Value'] = pd.to_numeric(df['Value'], errors='coerce')
        df['Validity'] = pd.to_numeric(df['Validity'], errors='coerce')
        df = df[
            df['Start'].notna()
            & df['Value'].notna()
            & (df['Value'] >= 0)
            & df['Validity'].isin(ALLOWED_VALIDITY)
        ].copy()
        if not df.empty:
            df['year'] = df['Start'].dt.year.astype(int)
            df = df[df['year'].between(FIRST_YEAR, LAST_YEAR)]
            if not df.empty:
                agg_raw = (
                    str(df['AggType'].dropna().iloc[0]).strip().lower()
                    if 'AggType' in df.columns and df['AggType'].notna().any()
                    else 'hour'
                )
                for yr, grp in df.groupby('year'):
                    yr_int = int(yr)
                    days_in_yr = 366 if calendar.isleap(yr_int) else 365
                    if agg_raw in ('hour', 'hr', 'h'):
                        n_obs = int(len(grp))
                        expected = days_in_yr * 24
                    elif agg_raw in ('day', 'd', 'var'):
                        n_obs = int(grp['Start'].dt.date.nunique())
                        expected = days_in_yr
                    else:
                        n_obs = int(grp['Start'].dt.date.nunique())
                        expected = days_in_yr
                    cap_pct = round(min(100.0, 100.0 * n_obs / expected), 2)
                    annual_rows.append({
                        'year': yr_int,
                        'mean_ugm3': float(grp['Value'].mean()),
                        'n_obs': n_obs,
                        'expected_obs': expected,
                        'data_capture_pct': cap_pct,
                        'agg_type': agg_raw,
                    })

    spo_cache_dir.mkdir(parents=True, exist_ok=True)
    cpath.write_text(
        json.dumps({'url': url, 'etag': etag, 'rows': annual_rows}, sort_keys=True),
        encoding='utf-8',
    )
    return annual_rows


def fetch(dest, cities):
    cache_dir = dest.parent / '.cache'
    spo_cache_dir = cache_dir / 'spo'
    meta_csv = _fetch_metadata_csv(cache_dir)

    non_uk = cities[cities['city'].isin(EEA_CITY_MAP)]
    url_rows = _list_city_parquet_urls(non_uk)
    meta_df = _load_matching_metadata(meta_csv)

    meta_lookup: dict[str, dict] = {}
    for _, r in meta_df.iterrows():
        sp_clean = r['sampling_point_clean']
        row_dict = r.to_dict()
        meta_lookup.setdefault(sp_clean, row_dict)
        meta_lookup.setdefault(sp_clean.split('/')[-1], row_dict)

    matched_items: list[dict] = []
    for item in url_rows:
        stem = item['sampling_point_stem']
        m = meta_lookup.get(stem) or meta_lookup.get(stem.split('/')[-1])
        if m is None:
            continue
        matched_items.append({**item, **m})

    print(
        f'EEA fetch: {len(url_rows)} candidate SPO URLs -> {len(matched_items)} matched '
        f'traffic/urban_background SPOs',
        file=sys.stderr,
        flush=True,
    )

    total = len(matched_items)
    completed = 0
    lock = threading.Lock()
    annual_records: list[dict] = []

    def _process(item: dict) -> list[dict]:
        nonlocal completed
        stats = _aggregate_spo_parquet(item['url'], spo_cache_dir)
        with lock:
            completed += 1
            if completed % 40 == 0 or completed == total:
                print(f'EEA progress: {completed}/{total} SPO blobs', file=sys.stderr, flush=True)
        out = []
        for s in stats:
            out.append({
                'city': item['city'],
                'country': item['country'],
                'station_id': item['station_id'],
                'sampling_point': item['sampling_point_clean'],
                'pollutant': item['pollutant'],
                'year': s['year'],
                'mean_ugm3': round(s['mean_ugm3'], 4),
                'n_obs': s['n_obs'],
                'expected_obs': s['expected_obs'],
                'data_capture_pct': s['data_capture_pct'],
                'agg_type': s['agg_type'],
                'dataset': item['dataset'],
                'station_type': item['mapped_type'],
                'station_area': item['Air Quality Station Area'],
                'lon': round(float(item['Longitude']), 6),
                'lat': round(float(item['Latitude']), 6),
            })
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=SPO_WORKERS) as pool:
        for batch in pool.map(_process, matched_items):
            annual_records.extend(batch)

    if not annual_records:
        raise ValueError('EEA fetch produced zero annual station records')

    station_meta_cols = [
        'city', 'country', 'station_id', 'sampling_point_clean', 'Air Pollutant',
        'mapped_type', 'Air Quality Station Type', 'Air Quality Station Area', 'Longitude', 'Latitude',
    ]
    matched_meta_df = (
        pd.DataFrame(matched_items)[station_meta_cols]
        .rename(columns={
            'sampling_point_clean': 'sampling_point',
            'Air Pollutant': 'AirPollutant',
            'mapped_type': 'station_type',
            'Air Quality Station Type': 'AirQualityStationType',
            'Air Quality Station Area': 'AirQualityStationArea',
            'Longitude': 'lon',
            'Latitude': 'lat',
        })
        .drop_duplicates()
        .sort_values(['city', 'station_id', 'sampling_point'])
    )
    matched_meta_df.to_csv(dest / STATIONS_META_FILE, index=False, encoding='utf-8', lineterminator='\n')

    annual_df = (
        pd.DataFrame(annual_records)
        .sort_values(['city', 'pollutant', 'station_id', 'year', 'dataset', 'sampling_point'])
        .reset_index(drop=True)
    )
    annual_df.to_csv(dest / ANNUAL_FILE, index=False, encoding='utf-8', lineterminator='\n')

    return {
        'version': f'{VERSION}; {len(annual_df)} spo-year rows across {annual_df["city"].nunique()} cities',
    }


def extract_stations(snapshot, cities) -> pd.DataFrame:
    """Offline station-year extractor shared with build.py and air_stations.py."""
    cols = ['city', 'station_id', 'year', 'pollutant', 'mean_ugm3', 'station_type', 'lon', 'lat', 'source']
    path = Path(snapshot) / ANNUAL_FILE
    if not path.exists():
        return pd.DataFrame(columns=cols)
    df = pd.read_csv(path, encoding='utf-8')
    if df.empty:
        return pd.DataFrame(columns=cols)

    df = df[df['city'].isin(set(cities['city']))].copy()
    df['year'] = pd.to_numeric(df['year'], errors='coerce')
    df['mean_ugm3'] = pd.to_numeric(df['mean_ugm3'], errors='coerce')
    df['data_capture_pct'] = pd.to_numeric(df['data_capture_pct'], errors='coerce')
    df = df[
        df['year'].between(FIRST_YEAR, LAST_YEAR)
        & df['mean_ugm3'].notna()
        & (df['mean_ugm3'] > 0)
        & (df['data_capture_pct'] >= MIN_DATA_CAPTURE_PCT)
        & df['station_type'].isin(['traffic', 'urban_background'])
    ].copy()
    if df.empty:
        return pd.DataFrame(columns=cols)

    df['year'] = df['year'].astype(int)
    # Prefer verified E1a over up-to-date E2a, then highest data capture when a station
    # has multiple sampling points or datasets in the same year.
    df['_ds_rank'] = np.where(df['dataset'] == 'E1a', 0, 1)
    df = df.sort_values(
        ['city', 'station_id', 'pollutant', 'year', '_ds_rank', 'data_capture_pct', 'sampling_point'],
        ascending=[True, True, True, True, True, False, True],
    )
    df = df.drop_duplicates(['city', 'station_id', 'pollutant', 'year'], keep='first')
    df['source'] = 'eea_airquality'
    return df[cols].reset_index(drop=True)


def to_city_year(snapshot, cities) -> pd.DataFrame:
    stations = extract_stations(Path(snapshot), cities)
    no2 = stations[stations['pollutant'] == 'NO2'].copy()
    if no2.empty:
        return pd.DataFrame(columns=['city', 'year', 'no2_mean_ugm3', 'no2_n_stations'])
    no2 = no2.drop_duplicates(['city', 'station_id', 'year'], keep='first')
    agg = (
        no2.groupby(['city', 'year'], as_index=False)
        .agg(
            no2_mean_ugm3=('mean_ugm3', 'mean'),
            no2_n_stations=('station_id', 'nunique'),
        )
    )
    agg['no2_mean_ugm3'] = agg['no2_mean_ugm3'].round(2)
    return agg[['city', 'year', 'no2_mean_ugm3', 'no2_n_stations']]
