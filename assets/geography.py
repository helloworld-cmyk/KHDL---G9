from pathlib import Path
from zipfile import ZipFile
import geopandas as gpd
from .network import provenance

FUA_URL = 'https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_FUA_UCDB2015_GLOBE_R2019A/V1-0/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0.zip'


def ensure_fua(root, city, client):
    dest = city.folder(root) / 'raw/fua_boundary.geojson'
    if dest.exists() and not client.refresh:
        return dest
    shared = root / 'datasets/_shared/geography'
    archive = client.download(FUA_URL, shared / 'ghsl_fua_2019.zip')
    with ZipFile(archive) as z:
        members = [n for n in z.namelist() if n.endswith('.gpkg')]
        if len(members) != 1:
            raise ValueError('Expected one official GHSL GeoPackage')
        gpkg = shared / Path(members[0]).name
        if not gpkg.exists():
            with z.open(members[0]) as source, gpkg.open('wb') as output:
                import shutil
                shutil.copyfileobj(source, output)
    geo = gpd.read_file(gpkg)
    selected = geo[geo.eFUA_name.eq(city.name)].to_crs(4326)
    if len(selected) != 1:
        raise ValueError(f'Ambiguous official FUA boundary for {city.name}')
    dest.parent.mkdir(parents=True, exist_ok=True)
    selected.to_file(dest, driver='GeoJSON')
    provenance(dest, FUA_URL, method='official_eFUA_name_selection', city=city.name)
    return dest
