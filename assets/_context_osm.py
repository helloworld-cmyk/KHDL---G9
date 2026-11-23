"""Fetch small SliceOSM PBF extracts and read their tagged point locations."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pandas as pd
import pyogrio
import requests
import shapely

from .network import sha256, write_json


SLICE_HOST = 'https://slice.openstreetmap.us'
POI_TAGS = ['amenity', 'shop', 'office']
POI_COLUMNS = ['osm_type', 'osm_id', *POI_TAGS, 'lon', 'lat']
LAYER_TYPES = {
    'points': 'node', 'lines': 'way', 'multipolygons': 'relation',
    'multilinestrings': 'relation', 'other_relations': 'relation',
}


def osm_config(path: Path) -> Path:
    default = Path(pyogrio.__file__).parent / 'gdal_data' / 'osmconf.ini'
    if not default.is_file():
        default = Path(pyogrio.get_gdal_config_option('GDAL_DATA') or '') / 'osmconf.ini'
    lines = default.read_text(encoding='utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('attributes='):
            fields = line.removeprefix('attributes=').split(',')
            lines[index] = 'attributes=' + ','.join(dict.fromkeys([*fields, *POI_TAGS]))
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path.resolve()


def fetch_slice(session: requests.Session, cache: Path, name: str, geometry: dict) -> tuple[Path, dict]:
    job_file = cache / f'{name}.json'
    pbf = cache / f'{name}.osm.pbf'
    if job_file.is_file():
        job = json.loads(job_file.read_text(encoding='utf-8'))
        if pbf.is_file() and job.get('upstream_sha256') and sha256(pbf) == job['upstream_sha256']:
            job.setdefault('downloaded_on', datetime.fromtimestamp(pbf.stat().st_mtime, timezone.utc).date().isoformat())
            return pbf, job
    else:
        job = {}
    if job:
        url = f'{SLICE_HOST}/api/{job["job_id"]}'
        with session.get(url, timeout=(15, 45)) as response:
            if response.status_code == 404:
                job = {}
            else:
                response.raise_for_status()
    if not job:
        request = {'Name': f'g9-d1-{name}', 'RegionType': 'geojson', 'RegionData': geometry}
        with session.post(f'{SLICE_HOST}/api/', json=request, timeout=(15, 45)) as response:
            response.raise_for_status()
            job = {'job_id': str(UUID(response.text.strip()))}
        write_json(job_file, job)
    print(f'SliceOSM {name}: waiting for extract {job["job_id"]}', flush=True)
    for _ in range(75):
        with session.get(f'{SLICE_HOST}/api/{job["job_id"]}', timeout=(15, 45)) as response:
            response.raise_for_status()
            status = response.json()
        if status['Complete']:
            break
        time.sleep(8)
    else:
        raise TimeoutError(f'SliceOSM extract timed out: {name}')
    pbf_url = f'{SLICE_HOST}/files/{job["job_id"]}.osm.pbf'
    pending = pbf.with_name(pbf.name + '.part')
    with session.get(pbf_url, stream=True, timeout=(15, 60)) as response:
        response.raise_for_status()
        with pending.open('wb') as stream:
            for chunk in response.iter_content(1 << 20):
                stream.write(chunk)
    if pending.stat().st_size != status['SizeBytes']:
        raise ValueError(f'SliceOSM extract size disagrees with job status: {name}')
    pending.replace(pbf)
    job.update(version=status['Timestamp'], source_url=pbf_url, upstream_sha256=sha256(pbf),
               downloaded_on=datetime.now(timezone.utc).date().isoformat())
    write_json(job_file, job)
    print(f'SliceOSM {name}: downloaded {pbf.stat().st_size:,} bytes', flush=True)
    return pbf, job


def read_pbf(path: Path, config: Path) -> pd.DataFrame:
    where = ' OR '.join(f'{tag} IS NOT NULL' for tag in POI_TAGS)
    parts = []
    for name, kind in LAYER_TYPES.items():
        frame = pyogrio.read_dataframe(
            path, sql=f'SELECT * FROM {name} WHERE {where}', sql_dialect='OGRSQL',
            CONFIG_FILE=str(config), COMPRESS_NODES='YES', MAX_TMPFILE_SIZE=64,
        )
        frame['osm_type'] = kind
        if name == 'multipolygons':
            ways = frame['osm_way_id'].notna()
            frame.loc[ways, 'osm_type'] = 'way'
            frame.loc[ways, 'osm_id'] = frame.loc[ways, 'osm_way_id']
        usable = frame.geometry.notna() & ~frame.geometry.is_empty & frame['osm_id'].notna()
        bounds = shapely.bounds(frame.loc[usable].geometry.array)
        subset = frame.loc[usable, ['osm_type', 'osm_id', *POI_TAGS]].copy()
        subset['osm_id'] = subset['osm_id'].astype('int64')
        subset['lon'] = (bounds[:, 0] + bounds[:, 2]) / 2
        subset['lat'] = (bounds[:, 1] + bounds[:, 3]) / 2
        parts.append(subset)
    return (pd.concat(parts, ignore_index=True)
            .drop_duplicates(['osm_type', 'osm_id']).sort_values(['osm_type', 'osm_id']).reset_index(drop=True))
