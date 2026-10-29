from dataclasses import dataclass, replace
from pathlib import Path

# Year scope of layer 1 (v2): 2015 to the last closed year.
YEAR_START = 2015
YEAR_END = 2025

# CARTO basemaps (non-commercial key), e.g. cx.providers.CartoDB.Positron(apikey=CARTO_API_KEY)
CARTO_API_KEY = "cb1_4uii_1_c7d935440a4e39bc9bdb04bc"


@dataclass(frozen=True)
class City:
    key: str
    name: str
    country: str
    years: tuple[int, ...]
    source: str
    bbox: tuple[float, float, float, float]
    authority: int | None = None
    primary_metric: str = 'AADT'
    paper_years: tuple[int, ...] = ()

    def folder(self, root: Path) -> Path:
        return root / "datasets" / self.country / self.name


DFT_SOURCE = "https://roadtraffic.dft.gov.uk/downloads"
DFT_ZIP = "https://storage.googleapis.com/dft-statistics/road-traffic/downloads/data-gov-uk/dft_traffic_counts_aadf.zip"
DFT_API = "https://roadtraffic.dft.gov.uk/api/average-annual-daily-flow"
MALMO_CSV = "https://opendata-api.malmo.se/dataset/c99dca2d-1e68-41bb-972e-04a5a1d5aeaa/resource/d8429eab-38c4-42f7-975f-4d0967f48a5c/download/trafikmatning_for_biltrafik.csv"
MALMO_WFS = "https://geoserver.city-of-malmo.datopian.com/geoserver/ckan/r_c2ec6145-fefd-4d49-a909-48a3e09a080b/wfs"
MALMO_LAYER = "ckan:r_c2ec6145-fefd-4d49-a909-48a3e09a080b"
ZURICH_CATALOG = "https://data.stadt-zuerich.ch/api/3/action/package_show"
GENEVA_SERVICES = (
    "https://vector.sitg.ge.ch/arcgis/rest/services/OTC_COMPTAGE_TRAFIC/FeatureServer/0",
    "https://thematic.sitg.ge.ch/arcgis/rest/services/GENIE_CIVIL/FeatureServer/6",
)
STOCKHOLM_SOURCE = "https://openstreetgs.stockholm.se/Home/Data/"

UK_YEARS = tuple(range(2015, 2024))
CITIES = {
    "malmo": City("malmo", "Malmo", "Sweden", tuple(range(2015, 2025)), "https://opendata.malmo.se/@malmo/trafikmatning-for-biltrafik", (12.7, 55.3, 13.4, 55.9)),
    "stockholm": City("stockholm", "Stockholm", "Sweden", tuple(range(2015, 2025)), STOCKHOLM_SOURCE, (17.4, 58.8, 19.2, 60.0)),
    "geneva": City("geneva", "Geneva", "Switzerland", (2017, 2019), "https://sitg.ge.ch/donnees/otc-comptage-trafic", (5.7, 46.0, 6.5, 46.5), primary_metric='AAWT'),
    "zurich": City("zurich", "Zurich", "Switzerland", (2024,), "https://data.stadt-zuerich.ch/dataset/sid_dav_verkehrszaehlung_miv_od2031", (8.2, 47.1, 8.9, 47.7)),
    "birmingham": City("birmingham", "Birmingham", "United Kingdom", UK_YEARS, DFT_SOURCE, (-2.4, 52.1, -1.4, 52.9), 141),
    "cardiff": City("cardiff", "Cardiff", "United Kingdom", UK_YEARS, DFT_SOURCE, (-3.6, 51.2, -2.8, 51.8), 19),
    "edinburgh": City("edinburgh", "Edinburgh", "United Kingdom", UK_YEARS, DFT_SOURCE, (-3.7, 55.6, -2.7, 56.3), 29),
    "glasgow": City("glasgow", "Glasgow", "United Kingdom", UK_YEARS, DFT_SOURCE, (-4.7, 55.5, -3.7, 56.3), 3),
    "london": City("london", "London", "United Kingdom", UK_YEARS, DFT_SOURCE, (-0.7, 51.2, 0.4, 51.8)),
    "manchester": City("manchester", "Manchester", "United Kingdom", UK_YEARS, DFT_SOURCE, (-2.6, 53.1, -1.8, 53.9), 85),
    "helsinki": City("helsinki", "Helsinki", "Finland", tuple(range(2015, 2024)), "https://hri.fi/data/en_GB/dataset/liikennemaarat-helsingissa", (24.6, 60.0, 25.3, 60.4)),
    "luxembourg": City("luxembourg", "Luxembourg", "Luxembourg", (2023,), "https://data.public.lu/fr/datasets/pch-comptage-trafic/", (5.82, 49.45, 6.40, 49.86)),
    "amsterdam": City("amsterdam", "Amsterdam", "Netherlands", (2019, 2025), "https://maps.amsterdam.nl/open_geodata/?k=253", (4.4, 52.1, 5.3, 52.7)),
    "oslo": City("oslo", "Oslo", "Norway", tuple(range(2015, 2024)), "https://trafikkdata.atlas.vegvesen.no/", (9.94, 59.48, 11.43, 60.27)),
    "lisbon": City("lisbon", "Lisbon", "Portugal", (2022, 2023), "https://dados.cm-lisboa.pt/dataset/monitorizacao-de-parametros-ambientais-da-cidade-de-lisboa-historico-15-07-2021-a-15-01-2024", (-9.30, 38.65, -9.0, 38.90)),
    "barcelona": City("barcelona", "Barcelona", "Spain", tuple(range(2018, 2025)), "https://dades.ajuntament.barcelona.cat/dades-basiques-de-mobilitat/", (2.0, 41.3, 2.25, 41.5), primary_metric='AAWT'),
    "valencia": City("valencia", "Valencia", "Spain", tuple(range(2016, 2023)), "https://valencia.opendatasoft.com/explore/dataset/qlik_datos_imd_mobilitat_enero_2016-diciembre-2022_coord/", (-0.55, 39.3, -0.25, 39.6), primary_metric='AAWT'),
}

PAPER_CITIES = CITIES.copy()
SOURCE_YEARS = {
    'barcelona': tuple(range(2021, 2026)),
    'malmo': tuple(range(2015, 2026)),
    'stockholm': tuple(range(2015, 2026)),
    'helsinki': tuple(range(2015, 2025)),
    'geneva': (2017, 2019, 2021, 2022, 2023, 2024, 2025),
    'zurich': (2024, 2025, 2026),
    'luxembourg': tuple(range(2016, 2026)),
    'amsterdam': (2019, 2025, 2030, 2035, 2040, 2050),
    'oslo': tuple(range(2015, 2026)),
    **{key: tuple(range(2015, 2026)) for key in ['birmingham','cardiff','edinburgh','glasgow','london','manchester']},
}
CITIES = {key: replace(city, years=SOURCE_YEARS.get(key, city.years), paper_years=city.years)
          for key, city in CITIES.items()}
CITIES['barcelona'] = replace(CITIES['barcelona'], source='https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id=aforaments-detall')


def select_cities(names: list[str]) -> list[City]:
    keys = list(CITIES) if names == ["all"] else names
    if keys == ["uk"]:
        keys = [k for k, c in CITIES.items() if c.country == "United Kingdom"]
    unknown = set(keys) - CITIES.keys()
    if unknown:
        raise ValueError(f"Unknown cities: {sorted(unknown)}. Choices: {', '.join(CITIES)}")
    return [CITIES[k] for k in dict.fromkeys(keys)]
