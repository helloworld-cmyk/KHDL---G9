"""UK D4 source: Department for Transport VEH0105 licensed cars by local authority."""

import re

import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, download_file, only_file, request
from ..ods import read_ods_sheets

ID = 'd4_dft_veh0105'
PATH = 'uk/dft_veh0105'
NAME = 'DfT VEH0105 (Licensed private cars at Q4 by local authority / London region; company cars excluded)'
VERSION = 'VEH0105 ODS'
LICENSE = 'Open Government Licence v3.0'
SOURCE_URL = 'https://www.gov.uk/government/statistical-data-sets/vehicle-licensing-statistics-data-tables'
CONTENT_API = 'https://www.gov.uk/api/content/government/statistical-data-sets/vehicle-licensing-statistics-data-tables'
FILE = 'veh0105.ods'

Q4_RE = re.compile(r'^(\d{4})\s+Q4$')


def fetch(dest, cities):
    content = request(CONTENT_API).json()
    attachments = [
        a for a in content['details'].get('attachments', [])
        if 'veh0105' in (a.get('url') or '').lower() or 'veh0105' in (a.get('title') or '').lower()
    ]
    if not attachments:
        raise ValueError('no VEH0105 attachment on DfT page')
    url = attachments[0]['url']
    download_file(url, dest / FILE, timeout=180)
    return {'version': f"VEH0105 ({content.get('public_updated_at', VERSION)})"}


def to_city_year(snapshot, cities):
    uk = cities[cities['geo'] == 'UK'][['city', 'uk_lad']].dropna(subset=['uk_lad']).copy()
    if uk.empty:
        return pd.DataFrame(columns=['city', 'year', 'cars_stock', 'vehicles_scope'])

    ods_path = only_file(snapshot, '*.ods')
    sheets = read_ods_sheets(ods_path, sheet_names={'VEH0105'})
    if 'VEH0105' not in sheets:
        raise ValueError(f'VEH0105 sheet missing in {ods_path}')
    raw = sheets['VEH0105']

    hdr_idx = next((i for i, r in enumerate(raw) if r and r[0] == 'Units'), None)
    if hdr_idx is None:
        raise ValueError(f'Units header row missing in {ods_path}')
    header = raw[hdr_idx]

    q4_cols: dict[int, int] = {}
    for col_idx, col_name in enumerate(header):
        m = Q4_RE.match(col_name.strip())
        if m:
            yr = int(m.group(1))
            if FIRST_YEAR <= yr <= LAST_YEAR:
                q4_cols[col_idx] = yr

    lad_to_city = dict(zip(uk['uk_lad'], uk['city']))
    rows = []
    for row in raw[hdr_idx + 1:]:
        if len(row) < 7:
            continue
        # Cars / Total fuel / Private keepership only. Company cars are counted
        # where the lease firm is registered, so fleets jump between LADs
        # (Birmingham company cars 250k in 2019, 24k in 2020).
        if row[1] != 'Cars' or row[2] != 'Total' or row[3] != 'Private':
            continue
        lad = row[5].strip()
        city = lad_to_city.get(lad)
        if city is None:
            continue
        unit_mult = 1000.0 if row[0].strip().lower() == 'thousands' else 1.0
        # London uses Greater London Region E12000007 (scope='city', per LO-2.2);
        # the other 5 UK cities match exact LAD rows.
        scope = 'city' if city == 'London' else 'uk_lad'
        for col_idx, yr in q4_cols.items():
            if col_idx >= len(row):
                continue
            val = pd.to_numeric(row[col_idx], errors='coerce')
            if pd.notna(val):
                rows.append({
                    'city': city,
                    'year': yr,
                    'cars_stock': round(float(val) * unit_mult),
                    'vehicles_scope': scope,
                })

    if not rows:
        return pd.DataFrame(columns=['city', 'year', 'cars_stock', 'vehicles_scope'])
    return pd.DataFrame(rows).drop_duplicates(['city', 'year'], keep='first')
