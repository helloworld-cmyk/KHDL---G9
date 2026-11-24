"""Registered sources. Each module defines:

ID, PATH (snapshot root under <external>), NAME, VERSION, LICENSE, SOURCE_URL;
fetch(dest, cities) -> dict | None: write the downloaded files into `dest` (network allowed),
    optionally return {'version': ..., 'source_url': ...} for MANIFEST.json;
to_city_year(snapshot, cities) -> DataFrame: offline, columns `city`, `year` plus the
    3B.9 columns (or the fuel inputs read by fuel.derive_fuel).

`cities` comes from common.load_cities: city, country, nuts2, nuts3, uk_lad, uk_itl3, lat, lon,
geo (Eurostat country code), currency.
"""

from . import bfs, desnz, fx, hicp, oil_bulletin, open_meteo, ssb

SOURCES = [oil_bulletin, desnz, ssb, bfs, fx, hicp, open_meteo]
