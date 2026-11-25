"""UK D6 source: DEFRA UK-AIR annual NO2/PM2.5 tables (ENV02 AURN) + SOS station metadata."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, download_file, request
from ..ods import read_ods_sheets

ID = 'd6_defra_ukair'
PATH = 'airquality/defra'
NAME = 'DEFRA UK-AIR annual NO2 and PM2.5 statistics (ENV02 AURN) + SOS station metadata'
VERSION = 'ENV02 Air Quality Statistics + UK-AIR SOS v1'
LICENSE = 'Open Government Licence v3.0'
SOURCE_URL = 'https://www.gov.uk/government/statistical-data-sets/env02-air-quality-statistics'
CONTENT_API = 'https://www.gov.uk/api/content/government/statistical-data-sets/env02-air-quality-statistics'
SOS_URL = 'https://uk-air.defra.gov.uk/sos-ukair/api/v1/stations'

NO2_FILE = 'no2_tables.ods'
PM25_FILE = 'pm25_tables.ods'
SOS_FILE = 'sos_stations.json'
MIN_DATA_CAPTURE_PCT = 75.0
MAX_MATCH_DISTANCE_KM = 40.0

# DEFRA names many Greater London AURN stations by borough rather than 'London ...'
# while cities_metadata.csv defines London as Greater London (33 boroughs, LO-2.2).
LONDON_BOROUGH_PREFIXES = (
    'Barking', 'Barnet', 'Bexley', 'Brent', 'Bromley', 'Camden',
    'City of London', 'Croydon', 'Ealing', 'Enfield', 'Greenwich',
    'Hackney', 'Hammersmith', 'Haringey', 'Harrow', 'Havering',
    'Hillingdon', 'Hounslow', 'Islington', 'Kensington',
    'Kingston upon Thames', 'Lambeth', 'Lewisham', 'Merton', 'Newham',
    'Redbridge', 'Richmond upon Thames', 'Southwark', 'Sutton',
    'Tower Hamlets', 'Waltham', 'Wandsworth', 'Westminster',
)
OTHER_UK_CITIES = ('Birmingham', 'Cardiff', 'Edinburgh', 'Glasgow', 'Manchester')

ODS_SHEET_MAP = {
    NO2_FILE: {
        'Table3_1a': ('NO2', 'traffic'),
        'Table3_1b': ('NO2', 'urban_background'),
    },
    PM25_FILE: {
        'Table2_1a': ('PM2.5', 'traffic'),
        'Table2_1b': ('PM2.5', 'urban_background'),
    },
}


def _find_ods_attachments(content: dict) -> dict[str, str]:
    attachments = content.get('details', {}).get('attachments', [])
    urls: dict[str, str] = {}
    for att in attachments:
        url = str(att.get('url') or '')
        title = str(att.get('title') or '').lower()
        fname = Path(url.split('?', 1)[0]).name.lower()
        if not fname.endswith('.ods'):
            continue
        if fname.startswith('no2_tables') or '(no2) tables' in title:
            urls.setdefault('NO2', url)
        elif fname.startswith('pm25_tables') or '(pm2.5) tables' in title:
            urls.setdefault('PM2.5', url)
    if 'NO2' not in urls:
        raise ValueError('NO2_Tables_*.ods attachment missing from ENV02 GOV.UK API response')
    if 'PM2.5' not in urls:
        raise ValueError('PM25_Tables_*.ods attachment missing from ENV02 GOV.UK API response')
    return urls


def fetch(dest, cities):
    content = request(CONTENT_API).json()
    urls = _find_ods_attachments(content)
    download_file(urls['NO2'], dest / NO2_FILE, timeout=180)
    download_file(urls['PM2.5'], dest / PM25_FILE, timeout=180)

    sos_data = request(SOS_URL).json()
    if isinstance(sos_data, list):
        sos_data = sorted(
            sos_data,
            key=lambda item: (
                str((item.get('properties') or {}).get('label') or ''),
                str((item.get('properties') or {}).get('id') or item.get('id') or ''),
            ),
        )
    (dest / SOS_FILE).write_text(
        json.dumps(sos_data, ensure_ascii=False, sort_keys=True, indent=1),
        encoding='utf-8',
    )
    updated = content.get('public_updated_at') or VERSION
    return {'version': f'DEFRA ENV02 ({updated})'}


def _parse_sos_coords(snapshot: Path) -> dict[str, tuple[float, float]]:
    sos_path = snapshot / SOS_FILE
    if not sos_path.exists():
        return {}
    raw = json.loads(sos_path.read_text(encoding='utf-8'))
    coords_by_name: dict[str, tuple[float, float]] = {}
    for item in raw:
        props = item.get('properties') or {}
        label = str(props.get('label') or '')
        if not label:
            continue
        # SOS labels look like "Camden Kerbside-Nitrogen dioxide (air)"
        station_key = label.split('-', 1)[0].strip().lower()
        geom = item.get('geometry') or {}
        coords = geom.get('coordinates') or []
        if len(coords) < 2:
            continue
        try:
            # DEFRA UK-AIR SOS returns [latitude, longitude, 'NaN'] (lat first, not GeoJSON lon/lat).
            lat = float(coords[0])
            lon = float(coords[1])
        except (TypeError, ValueError):
            continue
        if math.isfinite(lat) and math.isfinite(lon) and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            coords_by_name.setdefault(station_key, (lon, lat))
    return coords_by_name


def _haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def _match_uk_city(
    station: str,
    lon: float,
    lat: float,
    uk_centers: dict[str, tuple[float, float]],
) -> str | None:
    low = station.lower()
    matched_city: str | None = None
    if 'London' in uk_centers:
        if low.startswith('london ') or low == 'london' or any(
            low.startswith(p.lower() + ' ') or low == p.lower()
            for p in LONDON_BOROUGH_PREFIXES
        ):
            matched_city = 'London'
    if matched_city is None:
        for city in OTHER_UK_CITIES:
            if city in uk_centers and (low.startswith(city.lower() + ' ') or low == city.lower()):
                matched_city = city
                break
    if matched_city is None:
        return None
    if math.isfinite(lon) and math.isfinite(lat):
        c_lon, c_lat = uk_centers[matched_city]
        if _haversine_km(lon, lat, c_lon, c_lat) > MAX_MATCH_DISTANCE_KM:
            return None
    return matched_city


def _normalize_station_id(station_name: str) -> str:
    slug = re.sub(r'\s+', ' ', station_name.strip())
    return f'DEFRA:{slug}'


def _parse_ods_tables(
    ods_path: Path,
    sheet_meta: dict[str, tuple[str, str]],
    coords_by_name: dict[str, tuple[float, float]],
    uk_centers: dict[str, tuple[float, float]],
) -> list[dict]:
    if not ods_path.exists():
        return []
    sheets = read_ods_sheets(ods_path, sheet_names=set(sheet_meta))
    records: list[dict] = []
    for sheet_name, (pollutant, station_type) in sheet_meta.items():
        rows = sheets.get(sheet_name, [])
        hdr_idx = next(
            (i for i, r in enumerate(rows) if len(r) >= 3 and r[0].strip().lower() == 'year'
             and r[1].strip().lower() == 'station'),
            None,
        )
        if hdr_idx is None:
            continue
        header = [h.strip().lower() for h in rows[hdr_idx]]
        mean_idx = next((i for i, h in enumerate(header) if 'annual mean' in h), 2)
        cap_idx = next((i for i, h in enumerate(header) if 'data capture' in h), None)

        for row in rows[hdr_idx + 1:]:
            if len(row) <= mean_idx:
                continue
            yr_raw = row[0].strip()
            if not yr_raw.isdigit():
                continue
            yr = int(yr_raw)
            if not (FIRST_YEAR <= yr <= LAST_YEAR):
                continue
            station = re.sub(r'\s+', ' ', row[1].strip())
            if not station or station.lower() == 'all stations':
                continue
            val = pd.to_numeric(row[mean_idx], errors='coerce')
            if pd.isna(val) or not math.isfinite(float(val)) or float(val) <= 0.0:
                continue
            if cap_idx is not None and cap_idx < len(row):
                cap = pd.to_numeric(row[cap_idx], errors='coerce')
                # ENV02 publishes sites meeting QA thresholds but can include [z]/[x] or <75% flags
                if pd.notna(cap) and float(cap) < MIN_DATA_CAPTURE_PCT:
                    continue

            lon, lat = coords_by_name.get(station.lower(), (math.nan, math.nan))
            city = _match_uk_city(station, lon, lat, uk_centers)
            if city is None:
                continue
            records.append({
                'city': city,
                'station_id': _normalize_station_id(station),
                'year': yr,
                'pollutant': pollutant,
                'mean_ugm3': float(val),
                'station_type': station_type,
                'lon': lon,
                'lat': lat,
                'source': 'defra_ukair',
            })
    return records


def extract_stations(snapshot, cities) -> pd.DataFrame:
    """Offline station-year extractor shared with build.py and air_stations.py."""
    cols = ['city', 'station_id', 'year', 'pollutant', 'mean_ugm3', 'station_type', 'lon', 'lat', 'source']
    uk = cities[cities['geo'] == 'UK'][['city', 'lon', 'lat']]
    if uk.empty:
        return pd.DataFrame(columns=cols)
    uk_centers = {
        str(r['city']): (float(r['lon']), float(r['lat']))
        for _, r in uk.iterrows()
    }
    snapshot = Path(snapshot)
    coords_by_name = _parse_sos_coords(snapshot)

    rows: list[dict] = []
    for fname, sheet_meta in ODS_SHEET_MAP.items():
        rows.extend(_parse_ods_tables(snapshot / fname, sheet_meta, coords_by_name, uk_centers))

    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows)
    return df.drop_duplicates(['city', 'station_id', 'pollutant', 'year'], keep='first')[cols]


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
