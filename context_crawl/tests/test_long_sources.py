import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import openpyxl
import pandas as pd

from context_crawl.air_stations import OUTPUT_COLUMNS as AIR_COLUMNS
from context_crawl.air_stations import main as air_main
from context_crawl.common import load_cities
from context_crawl.macro import derive_macro
from context_crawl.ods import read_ods_sheets
from context_crawl.sources import (
    defra_airquality,
    eea_airquality,
    eurostat_gdp,
    eurostat_pop,
    eurostat_vehicles,
    uk_dft_veh,
    uk_ons_gdp,
    uk_ons_pop,
)

ROOT = Path(__file__).resolve().parents[2]
CITIES = ROOT / 'assets' / 'cities_metadata.csv'
CODES = ROOT / 'assets' / 'city_region_codes.csv'


def _jsonstat(dims, values):
    ids = list(dims)
    return {
        'id': ids,
        'size': [len(dims[d]) for d in ids],
        'dimension': {d: {'category': {'index': {c: i for i, c in enumerate(dims[d])}}} for d in ids},
        'value': {str(i): v for i, v in enumerate(values)},
    }


def _write_ods(path: Path, sheets: dict[str, list[list]]):
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<office:document-content '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">'
        '<office:body><office:spreadsheet>',
    ]
    for name, rows in sheets.items():
        parts.append(f'<table:table table:name="{escape(name)}">')
        for row in rows:
            parts.append('<table:table-row>')
            for val in row:
                if val is None or val == '':
                    parts.append('<table:table-cell/>')
                elif isinstance(val, (int, float)) and not isinstance(val, bool):
                    parts.append(
                        f'<table:table-cell office:value-type="float" office:value="{val}">'
                        f'<text>{val}</text></table:table-cell>'
                    )
                else:
                    parts.append(
                        f'<table:table-cell office:value-type="string">{escape(str(val))}</table:table-cell>'
                    )
            parts.append('<table:table-cell table:number-columns-repeated="5000"/>')
            parts.append('</table:table-row>')
        parts.append('</table:table>')
    parts.append('</office:spreadsheet></office:body></office:document-content>')
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('mimetype', 'application/vnd.oasis.opendocument.spreadsheet')
        zf.writestr('content.xml', ''.join(parts))


class LongSourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cities = load_cities(CITIES, CODES)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ods_reader_skips_padding_and_reads_floats(self):
        ods_path = self.dir / 'sample.ods'
        _write_ods(ods_path, {'S1': [['Year', 'Val'], [2019, 12.5], ['x', '']], 'Skip': [['a']]})
        parsed = read_ods_sheets(ods_path, sheet_names={'S1'})
        self.assertEqual(set(parsed), {'S1'})
        self.assertEqual(parsed['S1'], [['Year', 'Val'], ['2019', '12.5'], ['x']])

    def test_derive_macro_uk_and_eur(self):
        idx = pd.MultiIndex.from_tuples(
            [
                ('Vienna', 2015),
                ('Vienna', 2016),
                ('Geneva', 2025),
                ('London', 2015),
                ('London', 2016),
            ],
            names=['city', 'year'],
        )
        df = pd.DataFrame(
            {
                'fx_per_eur': [1.0, 1.0, 0.95, 0.72, 0.80],
                'hicp': [100.0, 102.0, 105.0, 100.0, 101.0],
                'gdp_meur': [80000.0, 82000.0, np.nan, np.nan, np.nan],
                'gdp_eur_hab_nominal': [45000.0, 45900.0, np.nan, np.nan, np.nan],
                'gdp_gbp_m': [np.nan, np.nan, np.nan, 400000.0, 416000.0],
                'gdp_gbp_hab_nominal': [np.nan, np.nan, np.nan, 45000.0, 46460.0],
                'cars_stock': [np.nan, np.nan, 420000.0, 2500000.0, 2600000.0],
                'population': [np.nan, np.nan, 520000.0, 8500000.0, 8600000.0],
                'vehicles_scope': ['nuts2', 'nuts2', 'nuts2', 'city', 'city'],
                'pop_scope': ['nuts3', 'nuts3', 'nuts3', 'city', 'city'],
                'cars_per_1000': [390.0, 392.0, np.nan, np.nan, np.nan],
            },
            index=idx,
        )
        out = derive_macro(df)
        self.assertNotIn('gdp_gbp_m', out.columns)
        self.assertAlmostEqual(out.loc[('Vienna', 2016), 'gdp_per_capita_real'], 45000.0)
        # Mismatched boundaries (nuts2 stock vs nuts3 population) must NOT derive cars_per_1000
        self.assertTrue(pd.isna(out.loc[('Geneva', 2025), 'cars_per_1000']))
        self.assertAlmostEqual(out.loc[('London', 2016), 'gdp_meur'], round(416000.0 / 0.80, 2))
        self.assertAlmostEqual(
            out.loc[('London', 2016), 'gdp_per_capita_real'],
            round(46460.0 / 1.01 / 0.72, 2),
        )
        self.assertAlmostEqual(
            out.loc[('London', 2015), 'cars_per_1000'],
            round(2500000.0 / 8500000.0 * 1000.0, 2),
        )

    def test_eurostat_vehicles_aliases_and_consistent_scope(self):
        # Vienna has 5 NUTS2 years -> stays purely nuts2 even if country has extra year 2020.
        # Lisbon uses PT1A alias (NUTS 2024) for 1 year only (<5) -> uses country series consistently.
        veh = _jsonstat(
            {'unit': ['NR', 'P_THAB'], 'geo': ['AT13', 'PT1A'], 'time': ['2015', '2016', '2017', '2018', '2019']},
            [
                700000, 705000, 710000, 715000, 720000,
                100000, np.nan, np.nan, np.nan, np.nan,
                380, 381, 382, 383, 384,
                400, np.nan, np.nan, np.nan, np.nan,
            ],
        )
        carhab = _jsonstat(
            {'geo': ['AT', 'PT'], 'time': ['2015', '2016', '2017', '2018', '2019', '2020']},
            [540, 545, 550, 555, 560, 565, 470, 480, 490, 500, 510, 520],
        )
        (self.dir / eurostat_vehicles.VEHST_FILE).write_text(json.dumps(veh), encoding='utf-8')
        (self.dir / eurostat_vehicles.CARHAB_FILE).write_text(json.dumps(carhab), encoding='utf-8')
        out = eurostat_vehicles.to_city_year(self.dir, self.cities)

        vienna = out[out['city'] == 'Vienna'].set_index('year')
        self.assertEqual(vienna['vehicles_scope'].unique().tolist(), ['nuts2'])
        self.assertNotIn(2020, vienna.index)  # never mixes 2020 country fallback into Vienna's NUTS2 series
        self.assertAlmostEqual(vienna.loc[2019, 'cars_per_1000'], 384.0)

        lisbon = out[out['city'] == 'Lisbon'].set_index('year')
        self.assertEqual(lisbon['vehicles_scope'].unique().tolist(), ['country'])
        self.assertAlmostEqual(lisbon.loc[2020, 'cars_per_1000'], 520.0)
        self.assertTrue(pd.isna(lisbon.loc[2015, 'cars_stock']))

    def test_uk_dft_veh0105_and_london_city_scope(self):
        ods_path = self.dir / uk_dft_veh.FILE
        rows = [
            ['Units', 'BodyType', 'Fuel', 'Keepership', 'ONS Sort', 'ONS Code', 'Region/LA', '2019 Q4', '2020 Q1'],
            ['Thousands', 'Cars', 'Total', 'Total', '01', 'E12000007', 'London', 2900.0, 2800.0],
            ['Thousands', 'Cars', 'Total', 'Private', '01', 'E12000007', 'London', 2600.5, 2500.0],
            ['Thousands', 'Cars', 'Total', 'Company', '01', 'E12000007', 'London', 299.5, 300.0],
            ['Thousands', 'Cars', 'Petrol', 'Private', '02', 'E12000007', 'London', 1500.0, 1400.0],
            ['Thousands', 'Cars', 'Total', 'Total', '03', 'E08000003', 'Manchester', 430.2, 175.0],
            ['Thousands', 'Cars', 'Total', 'Private', '03', 'E08000003', 'Manchester', 180.2, 175.0],
        ]
        _write_ods(ods_path, {'VEH0105': rows})
        out = uk_dft_veh.to_city_year(self.dir, self.cities).set_index(['city', 'year'])
        self.assertEqual(out.loc[('London', 2019), 'cars_stock'], 2600500)
        self.assertEqual(out.loc[('London', 2019), 'vehicles_scope'], 'city')
        self.assertEqual(out.loc[('Manchester', 2019), 'vehicles_scope'], 'uk_lad')
        self.assertEqual(out.loc[('Manchester', 2019), 'cars_stock'], 180200)  # Private, not Total
        self.assertNotIn(('London', 2020), out.index)  # Q1 ignored, only Q4 kept

    def test_eurostat_pop_consistent_scope_and_aliases(self):
        # All non-UK cities use uniform NUTS3 scope; NUTS 2024 aliases (NL32B, PT1A0) preferred over NUTS 2021
        n3 = _jsonstat(
            {'geo': ['FR101', 'NL329', 'NL32B', 'PT170', 'PT1A0'], 'time': ['2015', '2023', '2024']},
            [
                2200000, 2120000, 2110000,
                1300000, 1400000, np.nan,
                1310000, 1410000, 1420000,
                2800000, 2900000, np.nan,
                2300000, 2350000, 2360000,
            ],
        )
        (self.dir / eurostat_pop.NUTS3_FILE).write_text(json.dumps(n3), encoding='utf-8')
        out = eurostat_pop.to_city_year(self.dir, self.cities)

        paris = out[out['city'] == 'Paris'].set_index('year')
        self.assertEqual(paris['pop_scope'].unique().tolist(), ['nuts3'])
        self.assertEqual(paris.loc[2015, 'population'], 2200000)

        ams = out[out['city'] == 'Amsterdam'].set_index('year')
        self.assertEqual(ams['pop_scope'].unique().tolist(), ['nuts3'])
        self.assertEqual(ams.loc[2015, 'population'], 1310000)
        self.assertEqual(ams.loc[2024, 'population'], 1420000)

        lis = out[out['city'] == 'Lisbon'].set_index('year')
        self.assertEqual(lis['pop_scope'].unique().tolist(), ['nuts3'])
        self.assertEqual(lis.loc[2015, 'population'], 2300000)
        self.assertEqual(lis.loc[2024, 'population'], 2360000)

    def test_uk_ons_pop_and_gdp_with_itl_aliases(self):
        (self.dir / uk_ons_pop.FILE).write_text(
            'DATE_NAME,GEOGRAPHY_NAME,GEOGRAPHY_CODE,OBS_VALUE\n'
            '2019,London,E12000007,8961989\n'
            '2019,Birmingham,E08000025,1141816\n',
            encoding='utf-8',
        )
        pop_out = uk_ons_pop.to_city_year(self.dir, self.cities).set_index(['city', 'year'])
        self.assertEqual(pop_out.loc[('London', 2019), 'pop_scope'], 'city')
        self.assertEqual(pop_out.loc[('Birmingham', 2019), 'pop_scope'], 'uk_lad')

        wb = openpyxl.Workbook()
        s5 = wb.active
        s5.title = 'Table 5'
        s5.append(['Title'])
        s5.append(['ITL level', 'ITL code', 'Region name', '2019', '2020'])
        s5.append(['ITL1', 'TLI', 'London', 480000, 450000])
        s5.append(['ITL3', 'TLM32', 'Glasgow City', 24000, 23000])
        s7 = wb.create_sheet('Table 7')
        s7.append(['Title'])
        s7.append(['ITL level', 'ITL code', 'Region name', '2019', '2020'])
        s7.append(['ITL1', 'TLI', 'London', 54000, 50000])
        s7.append(['ITL3', 'TLM32', 'Glasgow City', 38000, 36000])
        wb.save(self.dir / uk_ons_gdp.FILE)
        gdp_out = uk_ons_gdp.to_city_year(self.dir, self.cities).set_index(['city', 'year'])
        self.assertEqual(gdp_out.loc[('London', 2019), 'gdp_scope'], 'city')
        self.assertEqual(gdp_out.loc[('Glasgow', 2019), 'gdp_scope'], 'nuts3')
        self.assertAlmostEqual(gdp_out.loc[('Glasgow', 2020), 'gdp_gbp_m'], 23000.0)

    def test_eurostat_gdp_computes_swiss_eur_hab(self):
        gdp = _jsonstat(
            {'unit': ['MIO_EUR', 'EUR_HAB'], 'geo': ['CH040', 'NL32B'], 'time': ['2020']},
            [150000.0, 90000.0, np.nan, 75000.0],
        )
        ch_pop = _jsonstat({'geo': ['CH040'], 'time': ['2020']}, [1500000.0])
        (self.dir / eurostat_gdp.FILE).write_text(json.dumps(gdp), encoding='utf-8')
        (self.dir / eurostat_gdp.CH_POP_FILE).write_text(json.dumps(ch_pop), encoding='utf-8')
        out = eurostat_gdp.to_city_year(self.dir, self.cities).set_index(['city', 'year'])
        self.assertAlmostEqual(out.loc[('Zurich', 2020), 'gdp_eur_hab_nominal'], 100000.0)
        self.assertAlmostEqual(out.loc[('Amsterdam', 2020), 'gdp_eur_hab_nominal'], 75000.0)

    def test_defra_eea_and_air_stations_offline_pipeline(self):
        ext = self.dir / 'ext'
        defra_snap = ext / defra_airquality.PATH / '2026-11-25'
        eea_snap = ext / eea_airquality.PATH / '2026-11-25'
        defra_snap.mkdir(parents=True)
        eea_snap.mkdir(parents=True)

        # Synthetic DEFRA snapshots (note SOS [lat, lon] order!)
        _write_ods(
            defra_snap / defra_airquality.NO2_FILE,
            {
                'Table3_1a': [
                    ['Year', 'Station', 'Annual mean NO2 concentration (µg/m3)', 'CI', 'Data capture (%)'],
                    [2019, 'All stations', 40.0, 2.0, '[z]'],
                    [2019, 'Camden Kerbside', 48.0, 0.0, 95.0],
                    [2019, 'London Farringdon Street', 44.0, 0.0, 90.0],  # no SOS coords -> stays in city mean only
                    [2019, 'Haringey Roadside', 30.0, 0.0, 60.0],  # < 75% capture -> dropped
                ],
                'Table3_1b': [
                    ['Year', 'Station', 'Annual mean NO2 concentration (µg/m3)', 'CI', 'Data capture (%)'],
                    [2019, 'Borehamwood Meadow Park', 20.0, 0.0, 95.0],  # outside Greater London -> excluded
                ],
            },
        )
        _write_ods(
            defra_snap / defra_airquality.PM25_FILE,
            {
                'Table2_1a': [
                    ['Year', 'Station', 'Annual Mean PM2.5 concentration (µg/m3)', 'CI', 'Data capture (%)'],
                    [2019, 'Camden Kerbside', 13.5, 0.0, 92.0],
                ],
                'Table2_1b': [['Year', 'Station', 'Annual Mean PM2.5 concentration (µg/m3)', 'CI', 'Data capture (%)']],
            },
        )
        sos = [
            {'properties': {'label': 'Camden Kerbside-Nitrogen dioxide'}, 'geometry': {'coordinates': [51.5442, -0.1753, 'NaN']}},
            {'properties': {'label': 'Borehamwood Meadow Park-Nitrogen dioxide'}, 'geometry': {'coordinates': [51.6612, -0.2705, 'NaN']}},
            {'properties': {'label': 'Haringey Roadside-Nitrogen dioxide'}, 'geometry': {'coordinates': [51.5993, -0.0682, 'NaN']}},
        ]
        (defra_snap / defra_airquality.SOS_FILE).write_text(json.dumps(sos), encoding='utf-8')

        defra_city = defra_airquality.to_city_year(defra_snap, self.cities).set_index(['city', 'year'])
        self.assertEqual(defra_city.loc[('London', 2019), 'no2_n_stations'], 2)
        self.assertAlmostEqual(defra_city.loc[('London', 2019), 'no2_mean_ugm3'], 46.0)

        # Synthetic EEA snapshot (prefers E1a over E2a; drops <75% capture & industrial)
        pd.DataFrame(
            [
                {'city': 'Vienna', 'country': 'AT', 'station_id': 'AT_S1', 'sampling_point': 'SP1', 'pollutant': 'NO2',
                 'year': 2019, 'mean_ugm3': 35.0, 'n_obs': 8500, 'expected_obs': 8760, 'data_capture_pct': 97.0,
                 'agg_type': 'hour', 'dataset': 'E1a', 'station_type': 'traffic', 'station_area': 'urban',
                 'lon': 16.37, 'lat': 48.21},
                {'city': 'Vienna', 'country': 'AT', 'station_id': 'AT_S1', 'sampling_point': 'SP1_UTD', 'pollutant': 'NO2',
                 'year': 2019, 'mean_ugm3': 99.0, 'n_obs': 8500, 'expected_obs': 8760, 'data_capture_pct': 97.0,
                 'agg_type': 'hour', 'dataset': 'E2a', 'station_type': 'traffic', 'station_area': 'urban',
                 'lon': 16.37, 'lat': 48.21},
                {'city': 'Vienna', 'country': 'AT', 'station_id': 'AT_S1', 'sampling_point': 'SP1_PM', 'pollutant': 'PM2.5',
                 'year': 2019, 'mean_ugm3': 12.2, 'n_obs': 8500, 'expected_obs': 8760, 'data_capture_pct': 97.0,
                 'agg_type': 'hour', 'dataset': 'E1a', 'station_type': 'traffic', 'station_area': 'urban',
                 'lon': 16.37, 'lat': 48.21},
                {'city': 'Vienna', 'country': 'AT', 'station_id': 'AT_LOW', 'sampling_point': 'SP2', 'pollutant': 'NO2',
                 'year': 2019, 'mean_ugm3': 15.0, 'n_obs': 2000, 'expected_obs': 8760, 'data_capture_pct': 40.0,
                 'agg_type': 'hour', 'dataset': 'E1a', 'station_type': 'urban_background', 'station_area': 'urban',
                 'lon': 16.38, 'lat': 48.22},
            ]
        ).to_csv(eea_snap / eea_airquality.ANNUAL_FILE, index=False, encoding='utf-8')

        eea_city = eea_airquality.to_city_year(eea_snap, self.cities).set_index(['city', 'year'])
        self.assertAlmostEqual(eea_city.loc[('Vienna', 2019), 'no2_mean_ugm3'], 35.0)
        self.assertEqual(eea_city.loc[('Vienna', 2019), 'no2_n_stations'], 1)

        out_pq = self.dir / 'air_quality_stations.parquet'
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = air_main(['--external', str(ext), '--output', str(out_pq)])
        self.assertEqual(rc, 0, buf.getvalue())
        pq_df = pd.read_parquet(out_pq)
        self.assertEqual(list(pq_df.columns), list(AIR_COLUMNS))
        self.assertEqual(len(pq_df), 2)
        camden = pq_df.set_index('station_id').loc['DEFRA:Camden Kerbside']
        self.assertAlmostEqual(float(camden['lon']), -0.1753, places=4)
        self.assertAlmostEqual(float(camden['lat']), 51.5442, places=4)
        self.assertAlmostEqual(float(camden['pm25_mean_ugm3']), 13.5, places=2)

        # Missing external exits with code 10
        with contextlib.redirect_stdout(io.StringIO()):
            rc_skip = air_main(['--external', str(self.dir / 'missing'), '--output', str(out_pq)])
        self.assertEqual(rc_skip, 10)


if __name__ == '__main__':
    unittest.main()
