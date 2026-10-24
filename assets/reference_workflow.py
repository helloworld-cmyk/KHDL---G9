import copy
import json
from contextlib import contextmanager
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from . import map_matching_OSM as shared
from . import osm_sources as snapshots
from .network import sha256, utc_now
from .source_schema import OSM_COLUMNS

REFERENCE = '10_processed_cities@9f6671a'


@contextmanager
def local_download(function_name, replacement):
    previous = getattr(shared, function_name)
    setattr(shared, function_name, replacement)
    try:
        yield
    finally:
        setattr(shared, function_name, previous)


def point_payload(data):
    payload = {'elements': []}
    for original in data.get('elements', []):
        if original.get('type') != 'way' or len(original.get('geometry', [])) < 2:
            continue
        if original.get('tags', {}).get('highway') not in shared.highway_importance:
            continue
        road = copy.deepcopy(original)
        tags = road['tags']
        for name in ['name', 'lanes:forward', 'lanes:backward']:
            tags.setdefault(name, np.nan)
        lanes = snapshots.numeric_tag(tags.get('lanes'))
        tags['lanes'] = str(int(lanes)) if lanes is not None and lanes.is_integer() else np.nan
        speed = snapshots.numeric_tag(tags.get('maxspeed'), speed=True)
        tags['maxspeed'] = str(speed) if speed is not None else 'nan'
        one = tags.get('oneway')
        tags['oneway'] = one if one in ['yes', 'no'] else np.nan
        payload['elements'].append(road)
    if not payload['elements']:
        raise ValueError('Snapshot has no motor-road candidates')
    return payload


def snapshot_graph(data):
    import osmnx as ox
    nodes, ways = {}, []
    for road in data.get('elements', []):
        if road.get('type') != 'way' or road.get('tags', {}).get('highway') not in snapshots.RANK:
            continue
        points, identifiers = road.get('geometry', []), road.get('nodes', [])
        if len(points) < 2:
            continue
        if len(identifiers) != len(points):
            raise ValueError('Reference HMM requires original node IDs; refresh the source snapshot')
        tags = road.get('tags', {})
        if tags.get('area') == 'yes' or tags.get('access') == 'private' or tags.get('motor_vehicle') == 'no' or tags.get('motorcar') == 'no':
            continue
        for identifier, point in zip(identifiers, points):
            nodes[identifier] = dict(type='node', id=identifier, **point)
        tags = dict(tags)
        tags.setdefault('name', '')
        tags.setdefault('maxspeed', 'nan')
        ways.append(dict(type='way', id=road['id'], nodes=identifiers, tags=tags))
    if not ways:
        raise ValueError('No usable drive graph in the verified snapshot')
    graph = ox.graph._create_graph([{'elements': [*nodes.values(), *ways]}], bidirectional=False)
    graph.graph['geometry'] = False
    return graph


def match_with_reference(frame, city, root, rematch=False, offline=True, line_method='hmm'):
    root = Path(root)
    if frame.empty:
        raise ValueError('No accepted source records to match')
    previous = city.folder(root) / 'treated/annual.csv'
    if not rematch and previous.is_file():
        old = pd.read_csv(previous, usecols=lambda c: c in ['geometry_wkt', 'osm_matching_method', 'osm_match_status'])
        complete = 'osm_match_status' in old and old.osm_match_status.isin(['matched','no_candidate_in_search']).all()
        if complete and 'geometry_wkt' in old and frame.geometry_wkt.isin(old.geometry_wkt).all():
            baseline = 'osm_matching_method' in old and old.osm_matching_method.str.contains('NOT reference HMM', na=False).any()
            result, checks = snapshots.match_for_demo(frame, city, root, offline=offline,
                line_method='geometry_baseline' if baseline else 'hmm')
            checks.update(reference=REFERENCE, rematched_this_run=False,
                          requested_line_method=line_method,
                          retained_legacy_baseline=bool(baseline),
                          note='Reused verified OSM attributes; actual prior algorithm retained in osm_matching_method')
            return result, checks

    if line_method != 'hmm':
        raise ValueError('New line matches use the shared HMM; legacy baseline is reusable only as an audited cache')
    data, cache = snapshots.fetch_roads(frame, city, root, offline=offline)
    roads = snapshots.read_roads(data)
    locations = frame[['geometry_wkt']].drop_duplicates().reset_index(drop=True)
    geo = gpd.GeoDataFrame(locations.copy(),
        geometry=shapely.from_wkt(locations.geometry_wkt.to_numpy()), crs=4326)
    # The matcher expects 2D lon/lat coordinates.
    geo.geometry = shapely.force_2d(geo.geometry.to_numpy())
    multipart_path = city.key == 'valencia' and geo.geom_type.eq('MultiLineString').any()
    if multipart_path:
        def longest_connected_line(geometry):
            merged = shapely.line_merge(geometry)
            if merged.geom_type == 'LineString':
                return merged
            parts = list(merged.geoms)
            lengths = gpd.GeoSeries(parts, crs=4326).to_crs(25830).length
            return parts[int(np.argmax(lengths))]
        geo.geometry = geo.geometry.map(longest_connected_line)
    if geo.geom_type.eq('Point').all():
        payload = point_payload(data)
        with local_download('_download_osm_roads', lambda *args, **kwargs: payload):
            matched = shared.points_matching(geo.copy(), cache_dir=None, retries=1, retry_delay=0)
        method = 'shared points_matching 9f6671a; source tag normalization; verified local snapshot'
    elif geo.geom_type.eq('LineString').all():
        graph = snapshot_graph(data)
        with local_download('_download_osm_graph', lambda *args, **kwargs: graph):
            matched = shared.lines_matching(geo.copy(), radius=30, interp=5,
                cache_dir=None, retries=1, retry_delay=0)
        method = 'shared lines_matching 9f6671a; PyTrack HMM/Viterbi; verified local snapshot'
        if multipart_path:
            method += '; longest connected source component for matching; full multipart source retained'
    else:
        raise ValueError('Normalize source geometry to Point or LineString before matching')

    attributes = {}
    for road in roads.itertuples():
        attributes[str(road.osmid)] = snapshots.road_attributes(road.osmid, road.tags, 0)
    rows = []
    for _, row in matched.iterrows():
        identifier = None if pd.isna(row.osmid) else str(int(row.osmid))
        if identifier is None:
            rows.append(dict.fromkeys(OSM_COLUMNS))
            continue
        if identifier not in attributes:
            raise ValueError('Shared matcher returned an OSM ID outside its source snapshot')
        values = dict(attributes[identifier])
        values['osm_distance'] = row.get('osm_distance', np.nan)
        rows.append(values)
    locations = pd.concat([locations, pd.DataFrame(rows)], axis=1)
    result = frame.merge(locations, on='geometry_wkt', validate='many_to_one')
    digest = sha256(cache)
    metadata = json.loads(cache.with_name(cache.name + '.metadata.json').read_text(encoding='utf-8'))
    result['osm_match_status'] = np.where(result.osmid.notna(), 'matched', 'no_candidate_in_search')
    result['osm_snapshot_sha256'] = digest
    result['osm_snapshot_date'] = metadata.get('osm_base_timestamp')
    result['osm_attribution'] = '© OpenStreetMap contributors; ODbL-1.0'
    result['osm_matching_method'] = method
    return result, dict(reference=REFERENCE, method=method, rematched_this_run=True,
        unique_source_geometries=len(geo), matched_point_years=int(result.osmid.notna().sum()),
        unmatched_point_years=int(result.osmid.isna().sum()), snapshot_sha256=digest,
        snapshot_file=str(cache.relative_to(root)), timestamp_utc=utc_now())
