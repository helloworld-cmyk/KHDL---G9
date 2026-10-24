import json
import re
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString
from .network import Client, provenance, sha256, utc_now, write_json
from .source_schema import OSM_COLUMNS

ENDPOINTS = ['https://overpass.private.coffee/api/interpreter',
             'https://maps.mail.ru/osm/tools/overpass/api/interpreter',
             'https://overpass-api.de/api/interpreter']
ORDER = ['motorway','motorway_link','trunk','trunk_link','primary','primary_link','secondary',
         'secondary_link','tertiary','tertiary_link','unclassified','residential','service','living_street']
RANK = {s:i+1 for i,s in enumerate(ORDER)}
PATTERN = '^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|living_street|service|(motorway|trunk|primary|secondary)_link)$'


def numeric_tag(value, speed=False):
    if value is None:
        return None
    s = str(value).strip().lower()
    match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(mph|km/h|kph)?', s)
    if not match:
        return None
    n = float(match[1])
    return n * 1.609344 if speed and match[2] == 'mph' else n


def road_attributes(osmid, tags, distance):
    one = tags.get('oneway')
    oneway = True if one in ['yes','1','true','-1'] else False if one in ['no','0','false'] else None
    if oneway is None and 'lanes:forward' in tags and 'lanes:backward' in tags:
        oneway = False
    return dict(osmid=str(osmid), osm_name=tags.get('name'), osm_type=tags.get('highway'),
                osm_lanes=numeric_tag(tags.get('lanes')), osm_oneway=oneway,
                osm_maxspeed=numeric_tag(tags.get('maxspeed'), speed=True), osm_distance=float(distance))


def read_roads(data):
    records = []
    for way in data.get('elements', []):
        points = way.get('geometry', [])
        if way.get('type') != 'way' or len(points) < 2:
            continue
        tags = way.get('tags', {})
        if tags.get('highway') not in RANK:
            continue
        records.append({'osmid':str(way['id']), 'tags':tags, 'rank':RANK[tags['highway']],
            'node_ids': way.get('nodes'),
            'geometry':LineString([(p['lon'],p['lat']) for p in points])})
    if not records:
        raise ValueError('OSM response contains no candidate motor roads; not treating this as unmatched traffic')
    return gpd.GeoDataFrame(records, geometry='geometry', crs=4326)


def fetch_roads(frame, city, root, refresh=False, offline=False):
    cache = city.folder(root) / 'raw' / 'osm' / 'roads.json'
    side = cache.with_name(cache.name + '.metadata.json')
    if cache.exists() and not refresh:
        manifest = json.loads(side.read_text(encoding='utf-8')) if side.exists() else {}
        if manifest.get('sha256') != sha256(cache):
            raise ValueError('OSM cache is missing its manifest or has changed; use --refresh-osm')
        bounds = gpd.GeoSeries(shapely.from_wkt(frame.geometry_wkt.to_numpy()),crs=4326).total_bounds
        cached = manifest.get('requested_bbox')
        if not cached or bounds[0] < cached[0] or bounds[1] < cached[1] or bounds[2] > cached[2] or bounds[3] > cached[3]:
            if not offline:
                return fetch_roads(frame, city, root, refresh=True, offline=False)
            raise ValueError('Traffic geometry lies outside cached OSM extent; use --refresh-osm')
        if manifest.get('coverage_method') == 'point_buffers_40m':
            if not set(frame.geometry_wkt).issubset(set(manifest.get('requested_geometry_wkts', []))):
                if not offline:
                    return fetch_roads(frame, city, root, refresh=True, offline=False)
                raise ValueError('New point geometry is outside the queried OSM point buffers; refresh snapshot')
        return json.loads(cache.read_text(encoding='utf-8')), cache
    if offline:
        raise FileNotFoundError(f'No verified OSM snapshot for {city.name}; run prepare online first')
    geo = gpd.GeoSeries(shapely.from_wkt(frame.geometry_wkt.to_numpy()), crs=4326)
    west,south,east,north = geo.total_bounds
    pad = .002
    query = f'[out:json][timeout:60];way["highway"~"{PATTERN}"]({south-pad},{west-pad},{north+pad},{east+pad});out geom;'
    coverage = {}
    if city.key == 'helsinki' and geo.geom_type.eq('Point').all():
        locations = frame.geometry_wkt.drop_duplicates().tolist()
        points = shapely.from_wkt(locations)
        query = '[out:json][timeout:60];(' + ''.join(
            f'way(around:40,{point.y},{point.x})["highway"];' for point in points) + ');out geom;'
        coverage = dict(coverage_method='point_buffers_40m', requested_geometry_wkts=locations)
    client = Client()
    from requests.adapters import HTTPAdapter
    client.session.mount('https://', HTTPAdapter(max_retries=0))
    errors = []
    endpoints = (['https://overpass.osm.ch/api/interpreter'] if city.country == 'Switzerland' else []) + ENDPOINTS
    for url in endpoints:
        try:
            print(f'  Requesting OSM roads: {url}', flush=True)
            try:
                response = client.session.post(url, data={'data':query}, timeout=(20,90), verify=client.verify)
                response.raise_for_status()
            except Exception:
                response = client.session.get(url, params={'data':query}, timeout=(20,90), verify=client.verify)
                response.raise_for_status()
            with response:
                data = response.json()
            if data.get('remark'):
                raise RuntimeError('Overpass returned incomplete/error result: '+data['remark'])
            read_roads(data)
            write_json(cache, data)
            provenance(cache, url, query=query, osm_base_timestamp=data.get('osm3s',{}).get('timestamp_osm_base'),
                license='ODbL-1.0', attribution='© OpenStreetMap contributors',
                requested_bbox=[west-pad,south-pad,east+pad,north+pad], **coverage)
            return data, cache
        except Exception as exc:
            errors.append(str(exc))
            print('  OSM mirror unavailable; trying the next configured instance.', flush=True)
    if geo.geom_type.eq('Point').all():
        locations = frame.geometry_wkt.drop_duplicates().tolist()
        points = shapely.from_wkt(locations)
        query = '[out:json][timeout:60];(' + ''.join(
            f'way(around:40,{point.y},{point.x})["highway"];' for point in points) + ');out geom;'
        for url in endpoints:
            try:
                print(f'  Requesting OSM at {len(points)} source locations: {url}', flush=True)
                try:
                    response = client.session.post(url, data={'data':query}, timeout=(20,90), verify=client.verify)
                    response.raise_for_status()
                except Exception:
                    response = client.session.get(url, params={'data':query}, timeout=(20,90), verify=client.verify)
                    response.raise_for_status()
                with response:
                    data = response.json()
                if data.get('remark'):
                    raise RuntimeError(data['remark'])
                read_roads(data)
                write_json(cache, data)
                provenance(cache, url, query=query, osm_base_timestamp=data.get('osm3s',{}).get('timestamp_osm_base'),
                    license='ODbL-1.0', attribution='© OpenStreetMap contributors',
                    requested_bbox=[west-pad,south-pad,east+pad,north+pad],
                    coverage_method='point_buffers_40m', requested_geometry_wkts=locations)
                return data, cache
            except Exception as exc:
                errors.append(str(exc))
    raise RuntimeError('OSM retrieval failed; retry later or use a verified cache. '+ '; '.join(errors))


def point_matches(points, roads):
    from pyproj import CRS, Transformer
    from shapely.ops import transform
    metric_roads = roads.to_crs(6933)
    metric_points = points.to_crs(6933)
    tree = roads.sindex
    results = []
    for idx, point in points.items():
        crs = CRS.from_proj4(f'+proj=aeqd +lat_0={point.y} +lon_0={point.x} +datum=WGS84 +units=m')
        to_local = Transformer.from_crs(4326, crs, always_xy=True).transform
        to_wgs = Transformer.from_crs(crs, 4326, always_xy=True).transform
        origin = transform(to_local, point)
        best = None
        for radius in range(3,20,3):
            buffer = transform(to_wgs, origin.buffer(radius).simplify(1))
            candidates = tree.query(buffer, predicate='intersects')
            if len(candidates):
                candidates = sorted(candidates, key=lambda i:(roads.iloc[i]['rank'], metric_roads.geometry.iloc[i].distance(metric_points.loc[idx]), str(roads.iloc[i].osmid)))
                chosen = candidates[0]
                road = roads.iloc[chosen]
                distance = metric_roads.geometry.iloc[chosen].distance(metric_points.loc[idx])
                best = road_attributes(road.osmid, road.tags, distance)
                best['osm_search_radius'] = radius
                break
        results.append(best or {**dict.fromkeys(OSM_COLUMNS), 'osm_search_radius':None})
    return pd.DataFrame(results, index=points.index)


def line_matches(geometries, roads, cache_file=None, snapshot_sha256=None):
    try:
        import osmnx as ox
        import networkx as nx
        from pytrack.matching import candidate, mpmatching_utils, mpmatching
    except ImportError as exc:
        raise RuntimeError('LineString HMM requires OSMnx, PyTrack and its computation dependencies') from exc
    from contextlib import redirect_stdout
    from io import StringIO
    nodes, ways = {}, []
    for road in roads.itertuples():
        ids = road.node_ids
        if not ids or len(ids) != len(road.geometry.coords):
            raise ValueError('HMM requires original OSM node IDs and complete way geometry')
        tags = road.tags
        if tags.get('area') == 'yes' or tags.get('access') == 'private' or tags.get('motor_vehicle') == 'no' or tags.get('motorcar') == 'no':
            continue
        for identifier, (lon, lat) in zip(ids, road.geometry.coords):
            nodes[identifier] = dict(type='node', id=identifier, lon=lon, lat=lat)
        ways.append(dict(type='way', id=int(road.osmid), nodes=ids, tags=tags))
    graph = ox.graph._create_graph([{'elements': [*nodes.values(), *ways]}], bidirectional=False)
    graph.graph['geometry'] = False
    edges = ox.graph_to_gdfs(graph, nodes=False)
    edge_tree = edges.sindex
    metric_lines = geometries.to_crs(geometries.estimate_utm_crs())
    envelopes = metric_lines.buffer(100).envelope.to_crs(4326)
    method = 'pytrack_hmm_5m_30m_crop100_snapshot_v1'
    saved = {}
    if cache_file and cache_file.is_file():
        previous = json.loads(cache_file.read_text(encoding='utf-8'))
        if previous.get('snapshot_sha256') == snapshot_sha256 and previous.get('method') == method:
            saved = previous.get('results', {})

    def checkpoint():
        if cache_file:
            write_json(cache_file, dict(snapshot_sha256=snapshot_sha256, method=method, results=saved))

    rows = []
    osm_lookup = roads.set_index('osmid')
    print(f'HMM: {len(geometries)} unique source lines; {len(graph)} OSM nodes; {len(saved)} cached matches', flush=True)
    for position, (index, line) in enumerate(geometries.items()):
        identity = line.wkt
        if identity in saved:
            rows.append(saved[identity])
            continue
        nearby = edge_tree.query(envelopes.loc[index], predicate='intersects')
        cropped_edges = edges.iloc[nearby]
        node_ids = set(cropped_edges.index.get_level_values(0)) | set(cropped_edges.index.get_level_values(1))
        local = graph.subgraph(node_ids).copy()
        xy = [(lat,lon) for lon,lat,*_ in line.coords]
        reason, path, gi = None, [], None
        if not local.number_of_edges():
            reason = 'no_motor_road_in_local_graph'
        else:
            with redirect_stdout(StringIO()):
                gi,candidates = candidate.get_candidates(local, xy, interp_dist=5, closest=True, radius=30)
            if len(candidates) < 2:
                reason = 'fewer_than_two_observations_with_candidates'
            else:
                trellis = mpmatching_utils.create_trellis(candidates)
                try:
                    with redirect_stdout(StringIO()):
                        _,predecessor = mpmatching.viterbi_search(gi,trellis,'start','target')
                except KeyError as exc:
                    # PyTrack raises KeyError('target') when the target is unreachable.
                    if exc.args != ('target',):
                        raise
                    predecessor = {}
                if 'target' not in predecessor:
                    reason = 'no_connected_viterbi_path'
                else:
                    try:
                        path = mpmatching_utils.create_path(gi,trellis,predecessor)
                    except (nx.NetworkXNoPath, nx.NodeNotFound):
                        reason = 'no_connected_viterbi_path'
        ids = []
        for u,v in zip(path[:-1],path[1:]):
            path_edges = gi.get_edge_data(u,v)
            if path_edges:
                edge = min(path_edges.values(),key=lambda e:e.get('length',float('inf')))
                values = edge.get('osmid',[])
                ids.extend(values if isinstance(values,list) else [values])
        if ids:
            chosen = str(pd.Series(ids).value_counts().index[0])
            if chosen not in osm_lookup.index:
                raise ValueError('HMM path contains a way absent from its own source snapshot')
            road = osm_lookup.loc[chosen]
            attributes = road_attributes(chosen,road.tags,0)
            attributes['osm_distance'] = None
            attributes['osm_match_detail'] = 'hmm_path_modal_way'
        else:
            attributes = {**dict.fromkeys(OSM_COLUMNS), 'osm_match_detail': reason or 'empty_hmm_path'}
        saved[identity] = attributes
        rows.append(attributes)
        if (position+1) % 25 == 0:
            checkpoint()
            print(f'  HMM {position+1}/{len(geometries)}; matched {sum(r.get("osmid") is not None for r in rows)}', flush=True)
    checkpoint()
    return pd.DataFrame(rows,index=geometries.index)


def line_geometry_baseline(geometries, roads):
    crs = geometries.estimate_utm_crs()
    lines = geometries.to_crs(crs)
    metric_roads = roads.to_crs(crs)
    rows = []
    for line in lines:
        n = min(21, max(3, int(np.ceil(line.length / 10)) + 1))
        samples = gpd.GeoSeries([line.interpolate(t, normalized=True) for t in np.linspace(0, 1, n)], crs=crs)
        indices, distances = metric_roads.sindex.nearest(samples, max_distance=18, return_distance=True, return_all=False)
        if not len(distances):
            rows.append(dict.fromkeys(OSM_COLUMNS)); continue
        votes = pd.DataFrame({'road': indices[1], 'distance': distances})
        ranked = votes.groupby('road').agg(votes=('road','size'), distance=('distance','mean')).sort_values(['votes','distance'], ascending=[False,True])
        chosen = int(ranked.index[0])
        road = roads.iloc[chosen]
        rows.append(road_attributes(road.osmid, road.tags, ranked.iloc[0].distance))
    return pd.DataFrame(rows, index=geometries.index)


def enrich(frame, city, root, refresh=False, offline=False, line_method='hmm'):
    data, cache = fetch_roads(frame,city,root,refresh,offline)
    roads = read_roads(data)
    locations = frame[['geometry_wkt']].drop_duplicates().reset_index(drop=True)
    geometries = gpd.GeoSeries(shapely.from_wkt(locations.geometry_wkt.to_numpy()),crs=4326)
    if geometries.geom_type.eq('Point').all():
        matches = point_matches(geometries,roads)
        method = 'point: AEQD radii 3..18m, highway priority then EPSG6933 distance'
    elif geometries.geom_type.eq('LineString').all():
        if line_method == 'geometry_baseline':
            matches = line_geometry_baseline(geometries, roads)
            method = 'line: demo sampled nearest-way baseline; NOT reference HMM'
        elif line_method == 'hmm':
            matches = line_matches(geometries,roads,cache.with_name('hmm_matches.json'),sha256(cache))
            method = 'line: PyTrack HMM/Viterbi, modal OSM way; same snapshot; 5m interpolation / 30m candidates / 100m graph crop'
        else:
            raise ValueError('Unknown line matching method')
    else:
        raise ValueError('City-specific geometry normalization required before OSM matching')
    locations = pd.concat([locations,matches],axis=1)
    out = frame.merge(locations,on='geometry_wkt',validate='many_to_one')
    out['osm_match_status'] = np.where(out.osmid.notna(),'matched','no_candidate_in_search')
    out['osm_snapshot_sha256'] = sha256(cache)
    manifest = json.loads(cache.with_name(cache.name+'.metadata.json').read_text(encoding='utf-8'))
    out['osm_snapshot_date'] = manifest.get('osm_base_timestamp')
    out['osm_attribution'] = '© OpenStreetMap contributors; ODbL-1.0'
    out['osm_matching_method'] = method
    if 'NOT reference HMM' in method:
        from .data_utils import flags_join
        out['quality_flags'] = out.quality_flags.map(lambda s: flags_join(s, 'demo_line_matching_not_paper_HMM'))
    return out, dict(method=method, snapshot_file=str(cache.relative_to(root)), snapshot_sha256=sha256(cache),
        snapshot_date=manifest.get('osm_base_timestamp'), candidate_ways=len(roads), matched_point_years=int(out.osmid.notna().sum()),
        unmatched_point_years=int(out.osmid.isna().sum()), timestamp_utc=utc_now())


def match_for_demo(frame, city, root, rematch=False, offline=True, line_method='hmm'):
    previous = city.folder(root) / 'treated/annual.csv'
    cache = city.folder(root) / 'raw/osm/roads.json'
    sidecar = cache.with_name(cache.name + '.metadata.json')
    if rematch or not previous.is_file():
        return enrich(frame, city, root, offline=offline, line_method=line_method)
    manifest = json.loads(sidecar.read_text(encoding='utf-8'))
    digest = sha256(cache)
    if manifest.get('sha256') != digest:
        raise ValueError('OSM snapshot has changed; verify it before reusing matches')
    old = pd.read_csv(previous, dtype={'osmid': 'string', 'station_id': 'string',
                                      'osm_oneway': 'boolean'}, low_memory=False)
    required = ['geometry_wkt', 'osm_match_status', 'osm_snapshot_sha256', *OSM_COLUMNS]
    if not set(required).issubset(old.columns):
        raise ValueError('Previous output lacks checked OSM attributes; run REMATCH_OSM=True')
    if not old.osm_snapshot_sha256.eq(digest).all():
        raise ValueError('Previous matches belong to a different OSM snapshot')
    if not old.osm_match_status.isin(['matched', 'no_candidate_in_search']).all():
        raise ValueError('Previous output contains unfinished OSM matching')
    if (old.osm_match_status.eq('matched') != old.osmid.notna()).any():
        raise ValueError('Previous OSM status and id disagree')
    extras = [c for c in ['osm_search_radius', 'osm_snapshot_date', 'osm_attribution', 'osm_matching_method', 'osm_match_detail'] if c in old]
    if 'osm_matching_method' in old:
        baseline = old.osm_matching_method.str.contains('NOT reference HMM', na=False).any()
        if baseline != (line_method == 'geometry_baseline'):
            raise ValueError('Cached line matching uses a different method; set REMATCH_OSM=True')
    lookup = old[required + extras].drop_duplicates()
    used = lookup[lookup.geometry_wkt.isin(frame.geometry_wkt)]
    if used.duplicated('geometry_wkt').any():
        raise ValueError('Previous OSM matches conflict for the same geometry')
    if not frame.geometry_wkt.isin(used.geometry_wkt).all():
        return enrich(frame, city, root, offline=offline, line_method=line_method)
    result = frame.merge(used, on='geometry_wkt', validate='many_to_one')
    if line_method == 'geometry_baseline':
        from .data_utils import flags_join
        result['quality_flags'] = result.quality_flags.map(lambda s: flags_join(s, 'demo_line_matching_not_paper_HMM'))
    return result, dict(method='reuse_verified_geometry_matches_for_demo',
        snapshot_file=str(cache.relative_to(root)), snapshot_sha256=digest,
        snapshot_date=manifest.get('osm_base_timestamp'),
        matched_point_years=int(result.osmid.notna().sum()),
        unmatched_point_years=int(result.osmid.isna().sum()),
        timestamp_utc=utc_now(), rematched_this_run=False)
