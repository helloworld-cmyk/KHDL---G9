import json
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from .network import sha256, utc_now, write_json
from .source_schema import KEY, OSM_COLUMNS, TARGETS, geojson_view
REQUIRED = KEY + ['country','geometry_wkt','AADT','AAWT','raw_name','raw_direction','raw_oneway',
    'raw_lanes','raw_techno','source_url','quality_flags','protocol','osm_match_status',*OSM_COLUMNS]


def read_reviewed_output(path, allowed_cities, allow_pending_osm=False):
    frame = pd.read_csv(path,dtype={'station_id':'string','direction':'string','osmid':'string'},encoding='utf-8-sig',low_memory=False)
    missing = set(REQUIRED)-set(frame.columns)
    if missing:
        raise ValueError(f'{path.name}: missing paper-schema columns {sorted(missing)}')
    if frame.empty:
        return frame
    for col in KEY:
        if frame[col].isna().any():
            raise ValueError(f'{path.name}: missing key {col}')
    if not frame.protocol.eq('paper_reproduction_v1').all():
        raise ValueError(f'{path.name}: outputs belong to different preprocessing protocols')
    statuses = ['matched','no_candidate_in_search']
    if allow_pending_osm:
        statuses.append('pending_snapshot_unavailable')
    if not frame.osm_match_status.isin(statuses).all():
        raise ValueError(f'{path.name}: OSM matching is pending or failed')
    if (frame.osm_match_status.eq('pending_snapshot_unavailable') & frame.osmid.notna()).any():
        raise ValueError(f'{path.name}: pending OSM row must not carry an old OSM id')
    if (frame.osm_match_status.eq('matched') & frame.osmid.isna()).any():
        raise ValueError(f'{path.name}: matched row without OSM id')
    unexpected = set(frame.city)-set(allowed_cities)
    if unexpected:
        raise ValueError(f'{path.name}: cities outside merge scope {sorted(unexpected)}')
    years = pd.to_numeric(frame.year,errors='coerce')
    if (~np.isfinite(years) | years.mod(1).ne(0)).any():
        raise ValueError(f'{path.name}: invalid year')
    frame['year'] = years.astype(int)
    for name,group in frame.groupby('city'):
        city = allowed_cities[name]
        if not group.country.eq(city.country).all() or not group.year.isin(city.years).all():
            raise ValueError(f'{path.name}: country/year scope mismatch for {name}')
        primary = city.primary_metric
        target = pd.to_numeric(group[primary],errors='coerce')
        if (~np.isfinite(target) | ~target.between(2,200000)).any():
            raise ValueError(f'{path.name}: primary target outside paper range')
    geometry = shapely.from_wkt(frame.geometry_wkt.fillna('').to_numpy(),on_invalid='ignore')
    if (~shapely.is_valid(geometry) | shapely.is_empty(geometry)).any():
        raise ValueError(f'{path.name}: invalid geometry')
    geometry_type = shapely.get_type_id(geometry)
    allowed = np.isin(geometry_type, [0, 1]) | (frame.city.eq('Valencia').to_numpy() & (geometry_type == 5))
    if not allowed.all():
        raise ValueError(f'{path.name}: unsupported source geometry; MultiLineString is allowed for Valencia GVA')
    return frame


def merge_outputs(root,cities,inputs=None,output=None,allow_incomplete=False,allow_pending_osm=False):
    root = Path(root).resolve()
    allowed = {city.name:city for city in cities}
    files = [Path(p).resolve() for p in inputs] if inputs else [city.folder(root)/'treated/annual.csv' for city in cities if (city.folder(root)/'treated/annual.csv').is_file()]
    if not files:
        raise ValueError('No prepared city outputs')
    if len(set(files)) != len(files):
        raise ValueError('The same input file was listed twice')
    frames = [read_reviewed_output(p,allowed,allow_pending_osm=allow_pending_osm) for p in files]
    combined = pd.concat(frames,ignore_index=True)
    if combined.empty:
        raise ValueError('Prepared files contain no observations')
    missing_cities = sorted(set(allowed)-set(combined.city))
    if missing_cities and not allow_incomplete:
        raise ValueError(f'Missing city outputs: {missing_cities}; use --allow-incomplete explicitly')
    if combined.duplicated(KEY,keep=False).any():
        raise ValueError('Overlapping output keys between files; resolve ownership first')
    combined = combined.sort_values(KEY).reset_index(drop=True)
    dest = Path(output).resolve() if output else root/'harmonized_traffic_data/traffic_data.csv'
    geo_dest = dest.with_suffix('.geojson')
    if dest in files or geo_dest in files:
        raise ValueError('Merge output must not overwrite a hand-off file')
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp = dest.with_name(dest.name+'.part')
    combined.to_csv(temp,index=False,encoding='utf-8-sig')
    geo = gpd.GeoDataFrame(geojson_view(combined),geometry=shapely.from_wkt(combined.geometry_wkt.to_numpy()),crs=4326)
    write_json(geo_dest,json.loads(geo.to_json(drop_id=True,na='null')))
    temp.replace(dest)
    manifest = dict(merged_at_utc=utc_now(),protocol='paper_reproduction_v1',records=len(combined),
        missing_cities=missing_cities,allow_incomplete=allow_incomplete,
        allow_pending_osm=allow_pending_osm,pending_osm_records=int(combined.osm_match_status.eq('pending_snapshot_unavailable').sum()),
        inputs=[dict(path=str(p),sha256=sha256(p)) for p in files],output_sha256=sha256(dest),
        csv_file=str(dest),geojson_file=str(geo_dest),geojson_sha256=sha256(geo_dest),
        policy='Merge reviewed wide point-year outputs; no additional filtering, interpolation or relabeling')
    write_json(dest.with_name(dest.name+'.merge.json'),manifest)
    from .reporting import compare_paper
    compare_paper(root,cities)
    return manifest
