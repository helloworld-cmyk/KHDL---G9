"""UK D5 source: ONS Regional GDP across all ITL regions (Tables 5 and 7)."""

import re

import openpyxl
import pandas as pd

from ..common import FIRST_YEAR, LAST_YEAR, download_file, only_file, request

ID = 'd5_ons_gdp'
PATH = 'uk/ons_gdp'
NAME = 'ONS Regional gross domestic product: all ITL regions (Tables 5 and 7)'
VERSION = '1998-2024 ITL GDP'
LICENSE = 'Open Government Licence v3.0'
SOURCE_URL = 'https://www.ons.gov.uk/economy/grossdomesticproductgdp/datasets/regionalgrossdomesticproductallnutslevelregions'
FILE = 'regional_gdp_itl.xlsx'

# ONS ITL 2025 recoded Scotland/Wales ITL3 regions stored as ITL 2021 in city_region_codes.csv
ITL_ALIASES = {
    'TLM82': ('TLM82', 'TLM32'),  # Glasgow City
    'TLM75': ('TLM75', 'TLM13'),  # City of Edinburgh
    'TLL22': ('TLL22', 'TLL52'),  # Cardiff and Vale of Glamorgan
}


def fetch(dest, cities):
    html = request(SOURCE_URL, headers={'User-Agent': 'Mozilla/5.0'}).text
    links = [
        l for l in re.findall(r'href="([^"]+\.xlsx)"', html, re.I)
        if 'regionalgrossdomesticproduct' in l.lower()
    ]
    if not links:
        raise ValueError('no ONS Regional GDP .xlsx link found')
    url = f'https://www.ons.gov.uk{links[0]}' if links[0].startswith('/') else links[0]
    download_file(url, dest / FILE, timeout=180, headers={'User-Agent': 'Mozilla/5.0'})
    version_tag = links[0].split('/')[-2] if '/' in links[0] else VERSION
    return {'version': f'ONS ITL GDP ({version_tag})'}


def _read_table(wb, sheet_name, uk, value_name):
    ws = wb[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)
    header = None
    for row in rows_iter:
        if row and len(row) > 3 and str(row[1]).strip() == 'ITL code':
            header = [str(c).strip() if c is not None else '' for c in row]
            break
    if header is None:
        raise ValueError(f'ITL code header row missing in {sheet_name}')

    year_cols = {
        idx: int(col)
        for idx, col in enumerate(header)
        if col.isdigit() and FIRST_YEAR <= int(col) <= LAST_YEAR
    }

    code_map = {}
    for _, crow in uk.iterrows():
        itl = crow['uk_itl3']
        for rank, alias in enumerate(ITL_ALIASES.get(itl, (itl,))):
            code_map[alias] = (crow['city'], rank)

    records = []
    for row in rows_iter:
        if not row or len(row) < 3:
            continue
        code = str(row[1]).strip() if row[1] is not None else ''
        if code not in code_map:
            continue
        city, rank = code_map[code]
        for idx, yr in year_cols.items():
            if idx >= len(row):
                continue
            val = pd.to_numeric(row[idx], errors='coerce')
            if pd.notna(val):
                records.append({'city': city, 'year': yr, value_name: float(val), '_rank': rank})

    if not records:
        return pd.DataFrame(columns=['city', 'year', value_name])
    df = pd.DataFrame(records).sort_values(['city', 'year', '_rank'])
    return df.drop_duplicates(['city', 'year'], keep='first')[['city', 'year', value_name]]


def to_city_year(snapshot, cities):
    uk = cities[cities['geo'] == 'UK'][['city', 'uk_itl3']].dropna(subset=['uk_itl3']).copy()
    if uk.empty:
        return pd.DataFrame(columns=['city', 'year', 'gdp_gbp_m', 'gdp_gbp_hab_nominal', 'gdp_scope'])

    xlsx_path = only_file(snapshot, '*.xlsx')
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        t5 = _read_table(wb, 'Table 5', uk, 'gdp_gbp_m')
        t7 = _read_table(wb, 'Table 7', uk, 'gdp_gbp_hab_nominal')
    finally:
        wb.close()

    merged = t5.merge(t7, on=['city', 'year'], how='outer')
    # London ITL1 covers Greater London (scope='city', per LO-2.2);
    # the other 5 UK cities use ITL3 (equivalent to NUTS3 in SCOPE_VALUES).
    merged['gdp_scope'] = merged['city'].map(lambda c: 'city' if c == 'London' else 'nuts3')
    return merged[['city', 'year', 'gdp_gbp_m', 'gdp_gbp_hab_nominal', 'gdp_scope']]
