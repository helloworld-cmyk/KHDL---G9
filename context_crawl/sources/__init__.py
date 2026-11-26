"""Registered sources. Each module defines:

ID, PATH (snapshot root under <external>), NAME, VERSION, LICENSE, SOURCE_URL;
fetch(dest, cities) -> dict | None: write the downloaded files into `dest` (network allowed),
    optionally return {'version': ..., 'source_url': ...} for MANIFEST.json;
to_city_year(snapshot, cities) -> DataFrame: offline, columns `city`, `year` plus the
    3B.9 columns (or the fuel inputs read by fuel.derive_fuel).

`cities` comes from common.load_cities: city, country, nuts2, nuts3, uk_lad, uk_itl3, lat, lon,
geo (Eurostat country code), currency.
"""

from . import (
    bfs, defra_airquality, desnz, eea_airquality, eurostat_gdp,
    eurostat_pop, eurostat_vehicles, fx, hicp, oil_bulletin,
    open_meteo, ssb, uk_dft_veh, uk_ons_gdp, uk_ons_pop,
)

SOURCES = [
    oil_bulletin, desnz, ssb, bfs, fx, hicp, open_meteo,
    eurostat_vehicles, uk_dft_veh, eurostat_pop, uk_ons_pop,
    eurostat_gdp, uk_ons_gdp, eea_airquality, defra_airquality,
]
