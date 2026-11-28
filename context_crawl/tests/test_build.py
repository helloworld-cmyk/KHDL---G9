import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import openpyxl
import pandas as pd

from context_crawl.__main__ import main
from context_crawl.build import COLUMNS
from context_crawl.common import jsonstat_frame, load_cities
from context_crawl.sources import bfs, ssb

ROOT = Path(__file__).resolve().parents[2]
CITIES = ROOT / 'assets' / 'cities_metadata.csv'
CODES = ROOT / 'assets' / 'city_region_codes.csv'
DAY = '2026-11-24'


def jsonstat(dims, values):
    ids = list(dims)
    return {
        'id': ids, 'size': [len(dims[d]) for d in ids],
        'dimension': {d: {'category': {'index': {c: i for i, c in enumerate(dims[d])}}} for d in ids},
        'value': {str(i): v for i, v in enumerate(values)},
    }


def weeks(year):
    return pd.date_range(f'{year}-01-05', f'{year}-12-31', freq='7D')


def write_oil_bulletin(path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = 'Prices with taxes'
    columns = ['AT_price_with_tax_euro95', 'AT_price_with_tax_diesel', 'CZ_price_with_tax_euro95',
               'CZ_price_with_tax_diesel', 'UK_price_with_tax_euro95', 'UK_price_with_tax_diesel']
    sheet.append(['Consumer prices', 'CTR'] + columns)
    sheet.append([None, None] + ['label'] * len(columns))
    sheet.append(['Date', None] + ['1000 l'] * len(columns))
    for year, at in ((2015, 1500.0), (2016, 1530.0)):
        for day in weeks(year):
            sheet.append([day.to_pydatetime(), None, at, at - 100, 1200.0, 1100.0, 999.0, 999.0])
    book.save(path)


def write_snapshots(external):
    def snap(path):
        directory = external / path / DAY
        directory.mkdir(parents=True)
        return directory

    write_oil_bulletin(snap('fuel/oil_bulletin') / 'prices_history.xlsx')
    lines = ['Date,ULSP pump,ULSD pump,duty,duty,vat,vat']
    lines += [f'{d:%d/%m/%Y},130,140,57,57,20,20' for y in (2015, 2016) for d in weeks(y)]
    (snap('fuel/desnz') / 'weekly.csv').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    fx = jsonstat({'currency': ['CZK', 'GBP'], 'time': ['2015', '2016']}, [27.0, 27.5, 0.72, 0.8])
    (snap('fuel/fx') / 'ert_bil_eur_a.json').write_text(json.dumps(fx), encoding='utf-8')
    hicp_dir = snap('fuel/hicp')
    hicp = jsonstat({'geo': ['AT', 'CZ'], 'time': ['2015', '2016']}, [100.0, 102.0, 100.0, 101.0])
    (hicp_dir / 'prc_hicp_aind.json').write_text(json.dumps(hicp), encoding='utf-8')
    (hicp_dir / 'ons_cpi_d7bt.csv').write_text('"Title","CPI"\n"2015","100.0"\n"2016","101.0"\n', encoding='utf-8')
    days = pd.date_range('2015-01-01', '2015-12-31')
    daily = {'time': [str(d.date()) for d in days],
             'precipitation_sum': [2.0 if i % 3 == 0 else 0.2 for i in range(len(days))],
             'snowfall_sum': [1.5 if i < 10 else 0.0 for i in range(len(days))],
             'temperature_2m_mean': [10.0] * len(days)}
    (snap('weather') / 'vienna.json').write_text(json.dumps({'daily': daily}), encoding='utf-8')


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.external = Path(self.tmp.name) / 'external'
        self.output = Path(self.tmp.name) / 'out' / 'city_year_context.csv'
        write_snapshots(self.external)

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, *extra):
        return run(['build', '--external', str(self.external), '--output', str(self.output), *extra])

    def test_table_shape_and_fuel_prices(self):
        code, out = self.build()
        self.assertEqual(code, 0, out)
        table = pd.read_csv(self.output, keep_default_na=True)
        self.assertEqual(list(table.columns), COLUMNS)
        self.assertEqual(len(table), 35 * 11)
        self.assertFalse(table.duplicated(['city', 'year']).any())
        row = table.set_index(['city', 'year'])
        self.assertAlmostEqual(row.loc[('Vienna', 2015), 'fuel_petrol_eur_l'], 1.5)
        self.assertAlmostEqual(row.loc[('Vienna', 2016), 'fuel_petrol_real'], 1.5)
        self.assertAlmostEqual(row.loc[('Vienna', 2015), 'fuel_diesel_eur_l'], 1.4)
        # CZ quoted in EUR: real = EUR * fx / (hicp/100) / fx_2015
        self.assertAlmostEqual(row.loc[('Brno', 2016), 'fuel_petrol_real'], round(1.2 * 27.5 / 1.01 / 27.0, 4))
        # UK from DESNZ in GBP, not the Oil Bulletin UK column
        self.assertAlmostEqual(row.loc[('London', 2016), 'fuel_petrol_eur_l'], round(1.30 / 0.8, 4))
        self.assertAlmostEqual(row.loc[('Glasgow', 2016), 'fuel_petrol_real'], round(1.30 / 1.01 / 0.72, 4))
        self.assertTrue(pd.isna(row.loc[('Oslo', 2015), 'fuel_petrol_eur_l']))
        self.assertTrue(pd.isna(row.loc[('Vienna', 2017), 'fuel_petrol_eur_l']))
        self.assertEqual(row.loc[('Vienna', 2015), 'rain_days_1mm'], 122)
        self.assertEqual(row.loc[('Vienna', 2015), 'snow_days'], 10)
        self.assertAlmostEqual(row.loc[('Vienna', 2015), 'temp_mean_c'], 10.0)
        self.assertEqual(table['snapshot_date'].unique().tolist(), [DAY])
        self.assertEqual(table['data_version'].str.len().unique().tolist(), [12])
        self.assertEqual(row.loc[('Vienna', 2015), 'nuts2'], 'AT13')
        self.assertIn('d3_ssb', json.loads(out)['missing_sources'])

    def test_rebuild_is_identical(self):
        self.build()
        first = self.output.read_bytes()
        self.build()
        self.assertEqual(first, self.output.read_bytes())

    def test_coverage_file(self):
        series = Path(self.tmp.name) / 'chi_so.csv'
        series.write_text('city,year,log_index,n_stations\nVienna,2016,0.1,5\n', encoding='utf-8')
        code, _ = self.build('--series', str(series))
        self.assertEqual(code, 0)
        cover = pd.read_csv(self.output.parent / 'do_phu.csv').set_index('nguon')
        self.assertEqual(list(cover.index), ['D3', 'D4', 'D1b', 'D5', 'D6', 'D7'])
        self.assertEqual(cover.loc['D3', 'so_thanh_pho_xet'], 1)
        self.assertEqual(cover.loc['D3', 'ket_luan_g1'], 'khong_dat')
        self.assertEqual(cover.loc['D7', 'ket_luan_g1'], 'khong_xet')

    def test_input_sets_traffic_fingerprint(self):
        traffic = Path(self.tmp.name) / 'traffic_clean.parquet'
        traffic.write_bytes(b'not really parquet')
        expected = hashlib.sha256(b'not really parquet').hexdigest()[:12]
        code, out = self.build('--input', str(traffic))
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)['data_version'], expected)
        table = pd.read_csv(self.output)
        self.assertEqual(table['data_version'].unique().tolist(), [expected])
        cover = pd.read_csv(self.output.parent / 'do_phu.csv')
        self.assertEqual(cover['data_version'].unique().tolist(), [expected])

    def test_missing_input_fails(self):
        code, _ = self.build('--input', str(Path(self.tmp.name) / 'none.parquet'))
        self.assertEqual(code, 1)
        self.assertFalse(self.output.exists())

    def test_missing_external_is_skipped(self):
        code, out = run(['build', '--external', str(Path(self.tmp.name) / 'none'), '--output', str(self.output)])
        self.assertEqual(code, 10)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertFalse(self.output.exists())


class ParserTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cities = load_cities(CITIES, CODES)

    def tearDown(self):
        self.tmp.cleanup()

    def test_jsonstat_list_values(self):
        data = jsonstat({'a': ['x', 'y'], 'b': ['1', '2', '3']}, [])
        data['value'] = [1, 2, 3, 4, None, 6]
        frame = jsonstat_frame(data)
        self.assertEqual(len(frame), 5)
        self.assertEqual(frame.loc[frame['value'] == 6, ['a', 'b']].values.tolist(), [['y', '3']])

    def test_ssb_monthly_to_year(self):
        months = [f'2015M{m:02d}' for m in range(1, 13)] + ['2016M01']
        values = [15.0] * 13 + [13.0] * 13
        data = jsonstat({'PetroleumProd': ['031', '035'], 'ContentsCode': ['Priser'], 'Tid': months}, values)
        (self.dir / ssb.FILE).write_text(json.dumps(data), encoding='utf-8')
        frame = ssb.to_city_year(self.dir, self.cities).set_index('year')
        self.assertEqual(frame['city'].unique().tolist(), ['Oslo'])
        self.assertAlmostEqual(frame.loc[2015, 'petrol_price'], 15.0)
        self.assertAlmostEqual(frame.loc[2015, 'diesel_price'], 13.0)
        self.assertTrue(pd.isna(frame.loc[2016, 'petrol_price']))  # one month only

    def test_bfs_monthly_to_year(self):
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.append(['Landesindex'])
        sheet.append(['Monat / Mois', 'Gas', 'Bleifrei 95\nsans plomb 95', 'Bleifrei 98', 'Diesel'])
        sheet.append([None, '1 kWh', '1 l', '1 l', '1 l'])
        for day in pd.date_range('2015-01-01', periods=12, freq='MS'):
            sheet.append([day.to_pydatetime(), 0.1, 1.5, 1.6, 1.55])
        book.save(self.dir / bfs.FILE)
        frame = bfs.to_city_year(self.dir, self.cities)
        self.assertEqual(sorted(frame['city']), ['Geneva', 'Zurich'])
        self.assertAlmostEqual(frame['petrol_price'].iloc[0], 1.5)
        self.assertAlmostEqual(frame['diesel_price'].iloc[0], 1.55)
        self.assertEqual(frame['price_currency'].iloc[0], 'CHF')


if __name__ == '__main__':
    unittest.main()
