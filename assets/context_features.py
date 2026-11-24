"""Prepare D1 source clips and build station or road-edge context offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
import shapely
from pyproj import CRS, Transformer
from rasterio.mask import mask
from rasterio.transform import rowcol
from scipy.spatial import cKDTree
from shapely.geometry import MultiPoint, mapping

from . import _context_osm
from .network import sha256, write_json


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'MANIFEST.json'
GHSL_URL = (
    'https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-pop/r2023a/54009/100m/2020/'
    'GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0.tif'
)
GHSL_VERSION = 'R2023A, 2020, 100 m, V1_0'
OVERPASS_URL = 'https://overpass-api.de/api/interpreter'
OSM_LICENSE = 'ODbL 1.0'
OSM_CREDIT = 'https://www.openstreetmap.org/copyright'
POI_TAGS = _context_osm.POI_TAGS
POI_COLUMNS = _context_osm.POI_COLUMNS
STATION_KEYS = ['city', 'location_id']
STATION_COLUMNS = [
    *STATION_KEYS, 'lon', 'lat', 'pop_500m', 'pop_1km', 'pop_density_1km',
    'poi_500m', 'dist_center_km', 'pop_year', 'data_version',
]
EDGE_CITIES = ('Vienna', 'Zurich', 'Hamburg', 'Oslo')
EDGE_COLUMNS = ['city', 'edge_id', *STATION_COLUMNS[2:]]
TO_METRES = Transformer.from_crs(4326, 3035, always_xy=True)
TO_WGS84 = Transformer.from_crs(3035, 4326, always_xy=True)
USER_AGENT = 'HUST-G9-Traffic-Research/0.1'


class MissingSources(Exception):
    """Required external files have not been prepared for this input."""


def read_stations(path: Path) -> tuple[pd.DataFrame, dict]:
    frame = pd.read_parquet(path, columns=[*STATION_KEYS, 'year', 'lon', 'lat'])
    if frame.empty or frame[[*STATION_KEYS, 'year']].isna().any().any():
        raise ValueError('Input needs nonempty city, location_id and year columns')
    frame[STATION_KEYS] = frame[STATION_KEYS].astype('string')
    valid = (frame.lon.between(-180, 180) & frame.lat.between(-90, 90)).fillna(False)
    # Prefer a usable position even if a later record for the station lacks coordinates.
    stations = (
        frame.assign(valid_position=valid)
        .sort_values(['valid_position', 'year', 'lon', 'lat'])
        .drop_duplicates(STATION_KEYS, keep='last')
        .sort_values(STATION_KEYS)
        .reset_index(drop=True)
    )
    stations.loc[~stations.pop('valid_position'), ['lon', 'lat']] = np.nan
    locations = frame.loc[valid, ['city', 'lon', 'lat']].drop_duplicates()
    regions = {}
    for city, group in locations.groupby('city'):
        x, y = TO_METRES.transform(group.lon.to_numpy(), group.lat.to_numpy())
        regions[city] = MultiPoint(np.column_stack([x, y])).convex_hull.buffer(2000)
    return stations.drop(columns='year'), regions


def read_manifest(external: Path) -> dict:
    path = external / MANIFEST
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {'sources': []}


def source_path(external: Path, record: dict) -> Path:
    path = (external / record['path']).resolve()
    if not path.is_relative_to(external.resolve()):
        raise ValueError(f'Invalid manifest path {record["path"]!r}')
    return path


def file_record(external: Path, path: Path) -> dict:
    return {'path': path.relative_to(external).as_posix(), 'bytes': path.stat().st_size,
            'sha256': sha256(path)}


def verify_file(external: Path, record: dict) -> Path:
    path = source_path(external, record)
    if not path.is_file():
        raise MissingSources(f'missing {record["path"]}; run download or obtain the D1 data bundle')
    if path.stat().st_size != record['bytes'] or sha256(path) != record['sha256']:
        raise ValueError(f'File does not match manifest checksum: {record["path"]}')
    return path


def d1_sources(manifest: dict) -> dict:
    return {(source['dataset'], source['city']): source for source in manifest['sources']
            if source.get('dataset') in ('ghsl', 'osm_poi')}


def save_source(external: Path, manifest: dict, source: dict) -> None:
    manifest['sources'] = [item for item in manifest['sources'] if item['id'] != source['id']]
    manifest['sources'].append(source)
    write_json(external / MANIFEST, manifest)


def make_source(external: Path, path: Path, dataset: str, city: str, region, **metadata) -> dict:
    return dict(id=f'd1_{dataset}_{city.casefold()}', dataset=dataset, city=city,
                coverage_wkt=region.wkt, coverage_crs='EPSG:3035',
                files=[file_record(external, path)], **metadata)


def coverage(source: dict):
    if source['coverage_crs'] != 'EPSG:3035':
        raise ValueError(f'Invalid coverage CRS for {source["id"]}')
    return shapely.from_wkt(source['coverage_wkt'])


def reproject(geometry, transformer: Transformer):
    return shapely.transform(geometry, lambda xy: np.column_stack(transformer.transform(*xy.T)))


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + '.part')
    frame.to_parquet(pending, index=False)
    pending.replace(path)


def download_ghsl(external: Path, manifest: dict, regions: dict) -> None:
    missing = missing_crops(external, manifest, 'ghsl', regions)
    if not missing:
        return
    (external / 'ghsl').mkdir(parents=True, exist_ok=True)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', GDAL_HTTP_TIMEOUT='45',
                      GDAL_HTTP_CONNECTTIMEOUT='15', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',
                      GDAL_HTTP_MULTIRANGE='SERIAL'), rasterio.open(GHSL_URL) as grid:
        if grid.crs.to_authority() != ('ESRI', '54009') or grid.res != (100, 100) or grid.nodata != -200:
            raise ValueError('Unexpected GHSL CRS, resolution or NoData code')
        to_grid = Transformer.from_crs(3035, grid.crs, always_xy=True)
        for city, region in missing.items():
            polygon = reproject(shapely.segmentize(region, 100), to_grid)
            values, affine = mask(grid, [mapping(polygon)], crop=True)
            path = external / 'ghsl' / f'{city.casefold()}.tif'
            pending = path.with_name(path.name + '.part')
            with rasterio.open(pending, 'w', driver='GTiff', count=1, crs=grid.crs,
                               height=values.shape[1], width=values.shape[2], dtype=values.dtype,
                               transform=affine, nodata=grid.nodata, compress='deflate', predictor=3) as target:
                target.write(values)
            pending.replace(path)
            save_source(external, manifest, make_source(
                external, path, 'ghsl', city, region, name='JRC GHSL GHS-POP',
                version=GHSL_VERSION, downloaded_on=datetime.now(timezone.utc).date().isoformat(),
                license='CC BY 4.0', source_url=GHSL_URL,
            ))
            print(f'GHSL {city}: {path.stat().st_size:,} byte', flush=True)


def missing_crops(external: Path, manifest: dict, dataset: str, regions: dict, stations=None, *, provider=None) -> dict:
    sources = d1_sources(manifest)
    missing = {}
    for city, region in regions.items():
        source = sources.get((dataset, city))
        reusable = False
        if source is not None and (provider is None or source.get('provider') == provider):
            existing = coverage(source)
            if dataset == 'ghsl':
                reusable = existing.buffer(1).covers(region)
            else:
                # A regional OSM extract can trim the outer buffer while fully covering all 500 m circles.
                group = stations.loc[stations.city.eq(city)].dropna(subset=['lon', 'lat'])
                reusable = covered(projected_points(group), existing, 500).all()
        if reusable:
            try:
                verify_file(external, source['files'][0])
                continue
            except MissingSources:
                pass
        missing[city] = region
    return missing


def osm_bbox(region) -> tuple[float, float, float, float]:
    bounds = reproject(shapely.segmentize(region, 100), TO_WGS84).bounds
    west, south, east, north = bounds
    precision = 1e6
    return (math.floor(south * precision) / precision, math.floor(west * precision) / precision,
            math.ceil(north * precision) / precision, math.ceil(east * precision) / precision)


def poi_frame(elements, region) -> pd.DataFrame:
    records = []
    for element in elements:
        kind = element['type']
        point = element if kind == 'node' else element.get('center', {})
        tags = element.get('tags', {})
        if point.get('lat') is None or point.get('lon') is None or not any(tag in tags for tag in POI_TAGS):
            continue
        records.append((kind, element['id'], *(tags.get(tag) for tag in POI_TAGS), point['lon'], point['lat']))
    frame = pd.DataFrame.from_records(records, columns=POI_COLUMNS).astype({
        'osm_type': 'string', 'osm_id': 'int64', 'lon': 'float64', 'lat': 'float64',
        **dict.fromkeys(POI_TAGS, 'string'),
    })
    if frame.empty:
        return frame
    points = projected_points(frame)
    return (frame.loc[shapely.covers(region, points)]
            .drop_duplicates(['osm_type', 'osm_id']).sort_values(['osm_type', 'osm_id']).reset_index(drop=True))


def download_osm(external: Path, manifest: dict, regions: dict, stations: pd.DataFrame, url: str) -> None:
    missing = missing_crops(external, manifest, 'osm_poi', regions, stations, provider='Overpass')
    if not missing:
        return
    # Use the same historical cutoff for all Overpass pulls, including a resumed download.
    date = next((s['version'] for s in d1_sources(manifest).values() if s.get('provider') == 'Overpass'), None)
    if date is None:
        date = datetime.now(timezone.utc).strftime('%Y-%m-%dT00:00:00Z')
    with requests.Session() as session:
        session.headers['User-Agent'] = USER_AGENT
        for city, region in missing.items():
            bbox = osm_bbox(region)
            places = ','.join(f'{coordinate:.6f}' for coordinate in bbox)
            query = f'[out:json][timeout:180][date:"{date}"];nwr[~"^(amenity|shop|office)$"~"."]({places});out center qt;'
            with session.get(url, params={'data': query}, timeout=(20, 220)) as response:
                response.raise_for_status()
                payload = response.json()
            if payload.get('remark') or 'elements' not in payload:
                raise ValueError(f'Overpass returned an incomplete response for {city}: {payload.get("remark")}')
            frame = poi_frame(payload['elements'], region)
            path = external / 'osm_poi' / f'{city.casefold()}.parquet'
            write_parquet(frame, path)
            save_source(external, manifest, make_source(
                external, path, 'osm_poi', city, region, name='OpenStreetMap contributors',
                provider='Overpass', version=date, downloaded_on=datetime.now(timezone.utc).date().isoformat(),
                api_osm_base=payload.get('osm3s', {}).get('timestamp_osm_base'),
                license=OSM_LICENSE, attribution=OSM_CREDIT, source_url=url, query=query,
            ))
            print(f'OSM {city}: {len(frame):,} POI', flush=True)


def slice_groups(regions: dict) -> list[dict]:
    groups = []
    group = {}
    area = 0.0
    for city, region in sorted(regions.items(), key=lambda item: -item[1].area):
        if group and area + region.area > 1.5e9:
            groups.append(group)
            group = {}
            area = 0.0
        group[city] = region
        area += region.area
    if group:
        groups.append(group)
    return groups


def download_slices(external: Path, manifest: dict, regions: dict, stations: pd.DataFrame) -> None:
    missing = missing_crops(external, manifest, 'osm_poi', regions, stations, provider='SliceOSM')
    if not missing:
        return
    cache = external / 'osm_poi' / '.slice_cache'
    cache.mkdir(parents=True, exist_ok=True)
    config = _context_osm.osm_config(cache / 'osmconf.ini')
    _context_osm.pyogrio.set_gdal_config_options({'CPL_TMPDIR': str(cache.resolve())})
    known = d1_sources(manifest)
    # Keep batch boundaries stable as successful cities are recorded in the manifest.
    slice_regions = {city: region for city, region in regions.items()
                     if city in missing or known.get(('osm_poi', city), {}).get('provider') == 'SliceOSM'}

    def acquire(group: dict) -> list[dict]:
        # The 30 m outward allowance exceeds the 10 m simplification tolerance.
        polygons = [reproject(shapely.segmentize(region.buffer(30).simplify(10), 300), TO_WGS84)
                    for region in group.values()]
        geometry = mapping(shapely.union_all(polygons))
        digest = hashlib.sha256(json.dumps(geometry).encode()).hexdigest()[:12]
        name = f'{next(iter(group)).casefold()}-{digest}'
        with requests.Session() as session:
            session.headers['User-Agent'] = USER_AGENT
            snapshot, metadata = _context_osm.fetch_slice(session, cache, name, geometry)
        features = _context_osm.read_pbf(snapshot, config)
        points = projected_points(features)
        records = []
        for city, region in group.items():
            if city not in missing:
                continue
            selected = features.loc[shapely.covers(region, points)]
            path = external / 'osm_poi' / f'{city.casefold()}.parquet'
            write_parquet(selected, path)
            records.append(make_source(
                external, path, 'osm_poi', city, region, name='OpenStreetMap contributors',
                provider='SliceOSM',
                license=OSM_LICENSE, attribution=OSM_CREDIT, poi_count=len(selected), **metadata,
            ))
            print(f'OSM {city}: {len(selected):,} POI', flush=True)
        return records

    failures = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        groups = [group for group in slice_groups(slice_regions) if missing.keys() & group.keys()]
        imports = {executor.submit(acquire, group): ', '.join(group) for group in groups}
        for future in as_completed(imports):
            try:
                for source in future.result():
                    save_source(external, manifest, source)
            except (OSError, ValueError, KeyError, RuntimeError, requests.RequestException) as exc:
                failures.append(f'{imports[future]}: {exc}')
                print(f'D1: {failures[-1]}', file=sys.stderr, flush=True)
    if failures:
        raise ValueError(f'{len(failures)} OSM groups could not be acquired; rerun to resume')


def projected_points(frame: pd.DataFrame):
    x, y = TO_METRES.transform(frame.lon.to_numpy(), frame.lat.to_numpy())
    return shapely.points(x, y)


def covered(points, region, radius: int) -> np.ndarray:
    return shapely.covers(region, points) & (shapely.distance(region.boundary, points) >= radius)


def populations(path: Path, group: pd.DataFrame, points, region) -> tuple[np.ndarray, np.ndarray, int]:
    xy = shapely.get_coordinates(points)
    with rasterio.open(path) as grid:
        raster = grid.read(1, masked=True)
        to_grid = Transformer.from_crs(4326, grid.crs, always_xy=True)
        centre_x, centre_y = to_grid.transform(group.lon.to_numpy(), group.lat.to_numpy())
        rows, cols = np.asarray(rowcol(grid.transform, centre_x, centre_y))
        inside = (rows >= 0) & (rows < grid.height) & (cols >= 0) & (cols < grid.width)
        data = raster.data.ravel()
        valid = ~np.ma.getmaskarray(raster).ravel() & np.isfinite(data) & (data >= 0)
        centres = np.zeros(len(group), dtype=bool)
        centres[inside] = valid[rows[inside] * grid.width + cols[inside]]
        row, col = np.indices(raster.shape)
        x, y = grid.transform @ (col.ravel() + 0.5, row.ravel() + 0.5)
        to_metres = Transformer.from_crs(grid.crs, 3035, always_xy=True)
        x, y = to_metres.transform(x, y)
    tree = cKDTree(np.column_stack([x, y]))
    sums = []
    for radius in (500, 1000):
        total = np.full(len(group), np.nan)
        indices = np.flatnonzero(centres & covered(points, region, radius))
        # Process bounded batches so dense edge tables do not hold every neighbourhood at once.
        for start in range(0, len(indices), 2048):
            batch = indices[start:start + 2048]
            for index, cells in zip(batch, tree.query_ball_point(xy[batch], radius)):
                if cells and valid[cells].all():
                    total[index] = data[cells].sum()
        sums.append(total)
    return sums[0], sums[1], int((~centres).sum())


def count_poi(path: Path, points, region) -> pd.arrays.IntegerArray:
    frame = pd.read_parquet(path, columns=['osm_type', 'osm_id', 'lon', 'lat'])
    if frame.duplicated(['osm_type', 'osm_id']).any():
        raise ValueError(f'Duplicate objects in {path}')
    eligible = covered(points, region, 500)
    result = pd.array([pd.NA] * len(points), dtype='Int64')
    tree = cKDTree(shapely.get_coordinates(projected_points(frame)))
    result[eligible] = tree.query_ball_point(shapely.get_coordinates(points[eligible]), 500, return_length=True)
    return result


def distance_to_centre(group: pd.DataFrame, centre: pd.Series) -> np.ndarray:
    lat1, lon1 = np.radians(group[['lat', 'lon']].to_numpy(dtype=float).T)
    lat2, lon2 = np.radians(centre[['lat', 'lon']].to_numpy(dtype=float))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def build(input_path: Path, external: Path, output: Path) -> dict:
    version = sha256(input_path)[:12]
    stations, regions = read_stations(input_path)
    sources = d1_sources(read_manifest(external))
    missing = [(dataset, city) for city in regions for dataset in ('ghsl', 'osm_poi')
               if (dataset, city) not in sources]
    if missing:
        summary = ', '.join(f'{dataset} {city}' for dataset, city in missing[:5])
        raise MissingSources(f'{len(missing)} city source files are missing ({summary}); run download first')
    paths = {key: verify_file(external, sources[key]['files'][0]) for key in sources if key[1] in regions}
    centres = pd.read_csv(ROOT / 'assets' / 'cities_metadata.csv').set_index('city_name')
    for name in ('pop_500m', 'pop_1km', 'dist_center_km'):
        stations[name] = np.nan
    stations['poi_500m'] = pd.array([pd.NA] * len(stations), dtype='Int64')
    city_counts = []
    for city, group in stations.groupby('city'):
        valid = group.dropna(subset=['lon', 'lat'])
        no_centre = len(group) - len(valid)
        if not valid.empty:
            points = projected_points(valid)
            ghsl = ('ghsl', city)
            osm = ('osm_poi', city)
            pop500, pop1000, outside = populations(paths[ghsl], valid, points, coverage(sources[ghsl]))
            stations.loc[valid.index, 'pop_500m'] = pop500
            stations.loc[valid.index, 'pop_1km'] = pop1000
            stations.loc[valid.index, 'poi_500m'] = count_poi(paths[osm], points, coverage(sources[osm]))
            stations.loc[valid.index, 'dist_center_km'] = distance_to_centre(valid, centres.loc[city])
            no_centre += outside
        missing_values = stations.loc[group.index, ['pop_500m', 'pop_1km', 'poi_500m']].isna()
        city_counts.append(dict(city=city, stations=len(group), ghsl_center_missing=no_centre,
                                stations_missing_any=int(missing_values.any(axis=1).sum()),
                                **{f'{column}_missing': int(count) for column, count in missing_values.sum().items()}))
    stations['pop_density_1km'] = stations['pop_1km'] / np.pi
    stations['pop_year'] = 2020
    stations['data_version'] = version
    totals = {column: sum(row[column] for row in city_counts) for column in city_counts[0] if column != 'city'}
    report = dict(data_version=version, pop_year=2020, poi_tags=POI_TAGS, cities=len(city_counts),
                  totals=totals, by_city=city_counts, sources=[sources[key] for key in sorted(paths)])
    write_parquet(stations[STATION_COLUMNS], output / 'station_context.parquet')
    write_json(output / 'sources.json', report)
    return report


def edge_midpoints(path: Path, city: str) -> tuple[pd.DataFrame, str]:
    """Read one GeoParquet row per directed edge and locate its half-length point."""
    if not path.is_file():
        raise MissingSources(f'missing N0 edge file {path.name}')
    edges = gpd.read_parquet(path, columns=['edge_id', 'geometry', 'network_date'])
    if edges.empty or edges.edge_id.isna().any() or edges.edge_id.duplicated().any():
        raise ValueError(f'N0 {city} requires nonempty, unique edge_id values')
    if edges.crs is None or not edges.crs.equals(CRS.from_epsg(4326), ignore_axis_order=True):
        raise ValueError(f'N0 {city} requires EPSG:4326 geometries')
    if edges.network_date.isna().any() or edges.network_date.nunique() != 1:
        raise ValueError(f'N0 {city} requires one network_date')

    edges = edges.sort_values('edge_id').reset_index(drop=True)
    lines = shapely.line_merge(edges.geometry.to_crs(3035).array)
    if (shapely.get_type_id(lines) != 1).any() or shapely.is_empty(lines).any():
        raise ValueError(f'N0 {city} contains an edge without a continuous line geometry')
    middle = shapely.line_interpolate_point(lines, 0.5, normalized=True)
    lon, lat = TO_WGS84.transform(shapely.get_x(middle), shapely.get_y(middle))
    if not (np.isfinite(lon).all() and np.isfinite(lat).all()):
        raise ValueError(f'N0 {city} contains an invalid midpoint')
    return pd.DataFrame({'city': city, 'edge_id': edges.edge_id, 'lon': lon, 'lat': lat}), str(edges.network_date.iat[0])


def download_edges(network: Path, external: Path, cities: list[str]) -> None:
    frames, regions = [], {}
    for city in cities:
        edges, _ = edge_midpoints(network / f'{city.casefold()}_edges.parquet', city)
        frames.append(edges)
        # Extra padding keeps the full 1 km radius inside the reprojected raster crop.
        regions[city] = MultiPoint(shapely.get_coordinates(projected_points(edges))).convex_hull.buffer(1100)
    manifest = read_manifest(external)
    download_ghsl(external, manifest, regions)
    download_slices(external, manifest, regions, pd.concat(frames, ignore_index=True))


def build_edges(input_path: Path, network: Path, external: Path, output: Path, cities: list[str]) -> dict:
    version = sha256(input_path)[:12]
    sources = d1_sources(read_manifest(external))
    files = {}
    for city in cities:
        for dataset in ('ghsl', 'osm_poi'):
            key = (dataset, city)
            if key not in sources:
                raise MissingSources(f'missing {dataset} source for {city}; run download-edges')
            files[key] = verify_file(external, sources[key]['files'][0])
        if not (network / f'{city.casefold()}_edges.parquet').is_file():
            raise MissingSources(f'missing N0 edge file for {city}')

    centres = pd.read_csv(ROOT / 'assets' / 'cities_metadata.csv').set_index('city_name')
    tables = output / 'edge_context'
    results = []
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output, prefix='.edge_context-') as directory:
        staging = Path(directory)
        for city in cities:
            path = network / f'{city.casefold()}_edges.parquet'
            edges, network_date = edge_midpoints(path, city)
            points = projected_points(edges)
            ghsl, osm = ('ghsl', city), ('osm_poi', city)
            ghsl_region, poi_region = coverage(sources[ghsl]), coverage(sources[osm])
            pop500, pop1000, outside = populations(files[ghsl], edges, points, ghsl_region)
            edges['pop_500m'] = pop500
            edges['pop_1km'] = pop1000
            edges['pop_density_1km'] = pop1000 / np.pi
            edges['poi_500m'] = count_poi(files[osm], points, poi_region)
            edges['dist_center_km'] = distance_to_centre(edges, centres.loc[city])
            edges['pop_year'] = 2020
            edges['data_version'] = version
            missing = edges[['pop_500m', 'pop_1km', 'poi_500m']].isna()
            table_path = staging / f'{city.casefold()}.parquet'
            write_parquet(edges[EDGE_COLUMNS], table_path)
            row = dict(city=city, edges=len(edges), network_date=network_date, network_sha256=sha256(path),
                       output=file_record(staging, table_path), ghsl_center_missing=outside,
                       outside_pop_500m=int((~covered(points, ghsl_region, 500)).sum()),
                       outside_pop_1km=int((~covered(points, ghsl_region, 1000)).sum()),
                       outside_poi_500m=int((~covered(points, poi_region, 500)).sum()),
                       edges_missing_any=int(missing.any(axis=1).sum()),
                       **{f'{column}_missing': int(count) for column, count in missing.sum().items()})
            results.append(row)
            print(f'D1 {city}: {len(edges):,} edges, {row["edges_missing_any"]:,} with missing values', flush=True)

        totals = {column: sum(row[column] for row in results) for column in results[0]
                  if isinstance(results[0][column], int)}
        report = dict(data_version=version, pop_year=2020, poi_tags=POI_TAGS, cities=len(results),
                      totals=totals, by_city=results, sources=[sources[key] for key in sorted(files)])
        write_json(staging / 'sources.json', report)
        tables.mkdir(exist_ok=True)
        for row in results:
            name = row['output']['path']
            (staging / name).replace(tables / name)
        (staging / 'sources.json').replace(tables / 'sources.json')
    return report


def baseline_input() -> Path:
    candidates = sorted(ROOT.glob('*/traffic_clean.parquet'))
    if len(candidates) != 1:
        raise ValueError('Specify --input when the default traffic_clean.parquet is absent or ambiguous')
    return candidates[0]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    fetch = commands.add_parser('download', help='Download only missing D1 source clips')
    fetch.add_argument('--external', type=Path, required=True)
    fetch.add_argument('--input', type=Path, help='Defaults to the project traffic_clean.parquet')
    fetch.add_argument('--overpass-url', default=OVERPASS_URL, help='Overpass interpreter endpoint')
    fetch.add_argument('--osm-provider', choices=('slice', 'overpass'), default='slice',
                       help='POI source provider (default: SliceOSM)')
    offline = commands.add_parser('build', help='Compute station context offline')
    offline.add_argument('--input', type=Path, required=True)
    offline.add_argument('--external', type=Path, required=True)
    offline.add_argument('--output', type=Path, required=True)
    edge_fetch = commands.add_parser('download-edges', help='Prepare D1 clips around N0 edge midpoints')
    edge_build = commands.add_parser('build-edges', help='Build context for N0 edges offline')
    for command in (edge_fetch, edge_build):
        command.add_argument('--network', type=Path, required=True)
        command.add_argument('--external', type=Path, required=True)
        command.add_argument('--cities', nargs='+', choices=EDGE_CITIES, default=list(EDGE_CITIES))
    edge_build.add_argument('--input', type=Path, required=True)
    edge_build.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'download':
            stations, regions = read_stations(args.input or baseline_input())
            manifest = read_manifest(args.external)
            download_ghsl(args.external, manifest, regions)
            if args.osm_provider == 'slice':
                download_slices(args.external, manifest, regions, stations)
            else:
                download_osm(args.external, manifest, regions, stations, args.overpass_url)
            print(f'D1: source data ready for {len(regions)} cities')
        elif args.command == 'download-edges':
            download_edges(args.network, args.external / 'edge_context', list(dict.fromkeys(args.cities)))
        elif args.command == 'build-edges':
            report = build_edges(args.input, args.network, args.external / 'edge_context',
                                 args.output, list(dict.fromkeys(args.cities)))
            print(json.dumps({key: report[key] for key in ('data_version', 'cities', 'totals')}))
        else:
            report = build(args.input, args.external, args.output)
            print(json.dumps({key: report[key] for key in ('data_version', 'cities', 'totals')}, ensure_ascii=False))
        return 0
    except MissingSources as exc:
        print(f'D1: {exc}')
        return 10
    except (OSError, ValueError, KeyError, requests.RequestException, shapely.GEOSException) as exc:
        print(f'D1: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
