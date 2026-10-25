##################
### Librairies ###
##################

import warnings

# Classics
import pandas as pd
import geopandas as gpd
import numpy as np
from tqdm import tqdm
import requests
import re
import time
from datetime import datetime, timezone

# OSMnx
import osmnx as ox
from osmnx._errors import InsufficientResponseError, ResponseStatusCodeError
# Turn response caching off: OSM is downloaded fresh on every run
ox.settings.use_cache = False
ox.settings.log_console = False
# Select useful tags
ox.settings.useful_tags_way = ['name', 'highway', 'lanes', 'oneway', 'maxspeed',  'lanes:backward', 'lanes:forward', 'junction']

# Pytrack
from pytrack.graph import distance
from pytrack.analytics import visualization
from pytrack.matching import candidate, mpmatching_utils, mpmatching

# Geometry
from shapely.geometry import box, Point, LineString

from pyproj import CRS, Transformer
from shapely.geometry import Point
from shapely.ops import transform

##############
### Points ###
##############

miles_to_km = 1.60934

# This is the ranking of highway importance for our algorithm
highway_importance = {
    "motorway": 1,
    "motorway_link": 2,
    "trunk": 3,
    "trunk_link": 4,
    "primary": 5,
    "primary_link": 6,
    "secondary": 7,
    "secondary_link": 8,
    "tertiary": 9,
    "tertiary_link": 10,
    "unclassified": 11,
    "residential": 12,
    "living_street": 13,
    "service": 13,
    "living_street": 14,

    # These are not requested:
    # "track": 15,
    # "path": 16,
    # "footway": 17,
    # "cycleway": 18,
    # "bridleway": 19,
    # "other": 20,
}

def geodesic_point_buffer(lat, lon, m):
    # Azimuthal equidistant projection
    aeqd_proj = CRS.from_proj4(
        f"+proj=aeqd +lat_0={lat} +lon_0={lon} +x_0=0 +y_0=0")
    tfmr = Transformer.from_proj(aeqd_proj, aeqd_proj.geodetic_crs)
    buf = Point(0, 0).buffer(m).simplify(1)  # distance in metres
    # return the simplified geometry bounding polygon
    return transform(tfmr.transform, buf)


def distances_from_point(gdf, lat, lon):
    # Azimuthal equidistant projection centred on the sensor (distances in metres)
    aeqd_proj = CRS.from_proj4(
        f"+proj=aeqd +lat_0={lat} +lon_0={lon} +x_0=0 +y_0=0")
    return gdf.to_crs(aeqd_proj).geometry.distance(Point(0, 0))


######################
### OSM tag values ###
######################

# OSM values of the oneway tag ('-1' is one-way against the way direction)
ONEWAY_VALUES = {'yes': True, 'true': True, '1': True, '-1': True,
                 'no': False, 'false': False, '0': False}
# Untagged ways that the OSM convention treats as one-way
IMPLIED_ONEWAY_HIGHWAYS = {'motorway', 'motorway_link'}
IMPLIED_ONEWAY_JUNCTIONS = {'roundabout', 'circular'}


def _is_missing(value):
    if isinstance(value, (list, tuple, np.ndarray)):
        return False
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


# Lane count: positive integers only ('2;1', '1.5' -> NaN)
def parse_lanes(value):
    if _is_missing(value) or isinstance(value, (bool, np.bool_, list, tuple, np.ndarray)):
        return np.nan
    if isinstance(value, (int, float, np.integer, np.floating)):
        number = float(value)
    elif re.fullmatch(r'\d+', str(value).strip()):
        number = float(str(value).strip())
    else:
        return np.nan
    return number if number > 0 and number.is_integer() else np.nan


# Speed limit in km/h; a number without unit uses default_unit ('mph' in the UK)
def parse_maxspeed(value, default_unit='km/h'):
    if default_unit not in ('km/h', 'mph'):
        raise ValueError("default_unit must be 'km/h' or 'mph'")
    if _is_missing(value) or isinstance(value, (bool, np.bool_, list, tuple, np.ndarray)):
        return np.nan
    if isinstance(value, (int, float, np.integer, np.floating)):
        number, unit = float(value), default_unit
    else:
        match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(mph|km/h)?', str(value).strip())
        if match is None:
            return np.nan
        number, unit = float(match.group(1)), match.group(2) or default_unit
    return number * miles_to_km if unit == 'mph' else number


# osm_oneway: tagged value; untagged with lanes:forward and lanes:backward -> False, otherwise NaN
def parse_oneway(oneway, lanes_forward=np.nan, lanes_backward=np.nan):
    if not _is_missing(oneway):
        return ONEWAY_VALUES.get(str(oneway).strip(), np.nan)
    if not _is_missing(lanes_forward) and not _is_missing(lanes_backward):
        return False
    return np.nan


# osm_oneway_implied: untagged motorways and roundabouts are one-way, other untagged ways two-way
def parse_oneway_implied(oneway, highway=np.nan, junction=np.nan):
    if not _is_missing(oneway):
        return ONEWAY_VALUES.get(str(oneway).strip(), np.nan)
    return highway in IMPLIED_ONEWAY_HIGHWAYS or junction in IMPLIED_ONEWAY_JUNCTIONS


def _ignore_cache_dir(cache_dir):
    if cache_dir is not None:
        warnings.warn('cache_dir is ignored: OSM is downloaded fresh on every run (no cache).',
                      FutureWarning, stacklevel=3)


def _download_date():
    return datetime.now(timezone.utc).date().isoformat()


def _validate_download_options(retries, retry_delay):
    try:
        attempts = int(retries)
        delay = float(retry_delay)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError('retries must be a positive integer and retry_delay a nonnegative number') from exc
    if isinstance(retries, (bool, np.bool_)) or attempts < 1 or attempts != retries:
        raise ValueError('retries must be a positive integer')
    if not np.isfinite(delay) or delay < 0:
        raise ValueError('retry_delay must be a nonnegative finite number')
    return attempts, delay


def _download_osm_roads(query, retries=3, retry_delay=15):
    retries, retry_delay = _validate_download_options(retries, retry_delay)
    headers = {
        'User-Agent': 'khdl_n9/1.0 (academic traffic dataset processing; Python requests)',
        'Accept': 'application/json',
    }
    download_errors = []
    endpoints = (
        'https://overpass-api.de/api/interpreter',
        'https://overpass.private.coffee/api/interpreter',
    )
    # retries counts requests across both endpoints
    for attempt in range(retries):
        endpoint = endpoints[attempt % len(endpoints)]
        try:
            response = requests.post(
                endpoint, data={'data': query}, headers=headers, timeout=(15, 150)
            )
            response.raise_for_status()
            payload = response.json()
            # Overpass can return HTTP 200 with an error and partial results.
            if not isinstance(payload, dict) or not isinstance(payload.get('elements'), list) or payload.get('remark'):
                detail = payload.get('remark', 'missing elements') if isinstance(payload, dict) else 'expected a JSON object'
                raise ValueError('Incomplete OSM response: ' + str(detail))
        except (requests.RequestException, ValueError) as exc:
            download_errors.append(f'{endpoint}: {exc}')
            print(f'OSM download failed: {endpoint} (attempt {attempt + 1}/{retries}).')
            if attempt + 1 < retries:
                wait_seconds = retry_delay * (2 ** attempt)
                print(f'Retrying in {wait_seconds:g} seconds...')
                time.sleep(wait_seconds)
        else:
            return payload
    raise RuntimeError('Cannot download OSM roads. ' + ' | '.join(download_errors))

def points_matching(gdf, start_radius = 3, increase_radius = 3, threshold_radius = 20,
                    *, maxspeed_unit='km/h', tile_size=None, retries=3, retry_delay=15, cache_dir=None):
    """
    gdf: GeoDataFrame with shapely Points geometries to match
    start_radius: float (in meters) to search nodes in OSM networks
    increase_radius: float (meters) to add recursively to the previous search radius
    threshold_radius: float (meters) limit to the searched perimeter
    maxspeed_unit: unit of maxspeed values without unit, 'km/h' (default) or 'mph' (UK)
    tile_size: optional maximum query box width/height in degrees (EPSG:4326)
    retries: maximum total number of download attempts per query across servers (default 3)
    retry_delay: first retry wait in seconds, doubled after each failure (default 15)
    cache_dir: ignored, OSM is not cached
    """
    _ignore_cache_dir(cache_dir)
    parse_maxspeed(np.nan, maxspeed_unit)  # validate the unit before downloading

    # Intialize results list
    closest_roads, highways, distances, lanes, oneway, speeds, osmids = list(), list(), list(), list(), list(), list(), list()
    oneway_implied, nearest_distances, n_candidates, importance_overrides = list(), list(), list(), list()
    # Extract bounding box
    xmin, ymin, xmax, ymax = gdf.total_bounds
    retries, retry_delay = _validate_download_options(retries, retry_delay)
    if not np.isfinite([xmin, ymin, xmax, ymax]).all():
        raise ValueError('Input geometries must have finite bounds')
    if tile_size is not None and (not np.isfinite(tile_size) or tile_size <= 0):
        raise ValueError('tile_size must be a positive number of degrees')

    # Prepare the request
    nx = max(1, int(np.ceil((xmax - xmin) / tile_size))) if tile_size else 1
    ny = max(1, int(np.ceil((ymax - ymin) / tile_size))) if tile_size else 1
    xs, ys = np.linspace(xmin, xmax, nx + 1), np.linspace(ymin, ymax, ny + 1)
    roads = {}
    for ix in range(nx):
        for iy in range(ny):
            print(f'Loading OSM area {ix * ny + iy + 1}/{nx * ny}...')
            query = (
                f'[out:json][timeout:120];(way({ys[iy]},{xs[ix]},{ys[iy+1]},{xs[ix+1]})[highway~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|living_street|service|(motorway|trunk|primary|secondary)_link)$"];);out geom;'
            )
            payload = _download_osm_roads(query, retries=retries, retry_delay=retry_delay)
            for road in payload['elements']:
                roads[road['id']] = road
    if not roads:
        raise ValueError('No OSM roads returned. Check the input bounds and CRS.')
    download_date = _download_date()

    # Treat response
    if roads:
        # Retrieve elements
        gdf_city = pd.json_normalize(list(roads.values()))
        # Transform geometries
        gdf_city['geometry'] = gdf_city.geometry.apply(lambda x : LineString([(d['lon'], d['lat']) for d in x]))
        # Create GeoDataFrame and retrieve useful features
        # (reindex: tags absent from the area become empty columns)
        gdf_city = gpd.GeoDataFrame(gdf_city.reindex(columns=['tags.highway', 'tags.name', 'tags.lanes', 'tags.maxspeed',
                                              'tags.oneway', 'tags.lanes:backward', 'tags.lanes:forward',
                                              'tags.junction', 'id', 'geometry']),
                    geometry = 'geometry',
                    crs = 'epsg:4326'
                    )
        # Rename columns
        gdf_city.rename(columns = {
                'tags.highway' : 'highway',
                'tags.name' : 'name',
                'tags.lanes':'lanes',
                'tags.oneway':'oneway',
                'tags.lanes:backward':'lanes:backward',
                'tags.lanes:forward':'lanes:forward',
                'tags.maxspeed':'maxspeed',
                'tags.junction':'junction',
                'id':'osmid'
                    }, inplace = True)
        print('City downloaded')

        # Convert lanes to float (positive integers only)
        gdf_city['lanes'] = gdf_city['lanes'].map(parse_lanes).astype(float)
        # Convert speeds to km/h ('N mph' happens in the UK)
        gdf_city['maxspeed'] = gdf_city['maxspeed'].map(lambda x: parse_maxspeed(x, maxspeed_unit)).astype(float)
        # Oneway, see parse_oneway and parse_oneway_implied
        gdf_city['osm_oneway'] = [parse_oneway(*tags) for tags in
                                  zip(gdf_city['oneway'], gdf_city['lanes:forward'], gdf_city['lanes:backward'])]
        gdf_city['osm_oneway_implied'] = [parse_oneway_implied(*tags) for tags in
                                          zip(gdf_city['oneway'], gdf_city['highway'], gdf_city['junction'])]

    for point in tqdm(gdf.geometry) :
        # Initialize empty gdf
        gdf_edges = gpd.GeoDataFrame()
        # Retrieve sensor location
        lon, lat = list(point.coords)[0]
        # Reset the search radius
        radius = start_radius

        # Search nearby roads
        while gdf_edges.shape[0] == 0 :
            # Create a buffer of a given radius
            buff = geodesic_point_buffer(lat, lon, m=radius)
            # Find roads within the buffer
            gdf_edges = gdf_city.clip(buff)

            # We increase the search radius
            radius += increase_radius
            if radius > threshold_radius :
                # Then we failed finding roads within a reasonable perimeter (18m)
                break

        # Find best candidate within the matched roads
        if gdf_edges.shape[0] > 0:

            # Assign distance metric in meters
            # (azimuthal equidistant projection centred on the sensor)
            gdf_edges["distance"] = distances_from_point(gdf_edges, lat, lon)

            # Assign importance ranking
            gdf_edges["importance"] = gdf_edges["highway"].apply(lambda x: highway_importance[x])

            # Find the closest edge based on importance and then distance
            closest_edge = gdf_edges.sort_values(by=["importance", "distance"]).iloc[0]

            # Save relevant features
            closest_roads.append(closest_edge["name"])
            highways.append(closest_edge["highway"])
            lanes.append(closest_edge["lanes"])
            distances.append(closest_edge["distance"])
            speeds.append(closest_edge["maxspeed"])
            osmids.append(closest_edge["osmid"])
            # Sometimes oneway attribute is absent but there are lanes backward/forward indicating the osmid accounts for both direction
            oneway.append(closest_edge["osm_oneway"])
            oneway_implied.append(closest_edge["osm_oneway_implied"])
            # Matching diagnostics
            nearest_distances.append(gdf_edges["distance"].min())
            n_candidates.append(gdf_edges.shape[0])
            importance_overrides.append(bool(closest_edge["distance"] > gdf_edges["distance"].min()))

        else : # Found no OSM ways within the requested polygon.
            print('Value Error - No roads found nearby current index')
            closest_roads.append(np.nan)
            highways.append(np.nan)
            lanes.append(np.nan)
            oneway.append(np.nan)
            distances.append(np.nan)
            speeds.append(np.nan)
            osmids.append(np.nan)
            oneway_implied.append(np.nan)
            nearest_distances.append(np.nan)
            n_candidates.append(0)
            importance_overrides.append(np.nan)

    # Update results in the gdf
    gdf['osm_name'] = closest_roads
    gdf['osm_type'] = highways
    gdf['osm_lanes'] = lanes
    gdf['osm_oneway'] = pd.array(oneway, dtype='boolean')
    gdf['osm_distance'] = distances
    gdf['osm_maxspeed'] = speeds
    gdf['osmid'] = osmids
    gdf['osm_oneway_implied'] = pd.array(oneway_implied, dtype='boolean')
    gdf['osm_nearest_distance'] = nearest_distances
    gdf['osm_n_candidates'] = n_candidates
    gdf['importance_override'] = pd.array(importance_overrides, dtype='boolean')
    gdf['osm_download_date'] = download_date

    # Show information
    print('We failed to match', gdf.osmid.isna().sum(), 'sensors')
    print('...on a total of', gdf.shape[0], 'sensors')

    return gdf


###################
### LineStrings ###
###################
# With LineStrings, we can use more refined map matching techniques such as the ones provided by Pytrack

# Utils
def main_occurence(x):
    m=0
    champ=None
    for k in x :
        if x.count(k) > m:
            champ = k
            m = x.count(k)
    return champ


# Raise 429/504 so that our retry loop handles them
def _raise_overpass_retry_status(response, *args, **kwargs):
    url = response.url.split('?', 1)[0].rstrip('/')
    if url.endswith('/interpreter') and response.status_code in (429, 504):
        response.raise_for_status()
    return response


def _download_osm_graph(gdf, name=None, *, retries=3, retry_delay=15):
    retries, retry_delay = _validate_download_options(retries, retry_delay)
    previous = {
        'use_cache': ox.settings.use_cache,
        'requests_kwargs': ox.settings.requests_kwargs,
        'overpass_rate_limit': ox.settings.overpass_rate_limit,
    }
    request_kwargs = dict(previous['requests_kwargs'])
    hooks = dict(request_kwargs.get('hooks') or {})
    response_hooks = hooks.get('response') or []
    if callable(response_hooks):
        response_hooks = [response_hooks]
    hooks['response'] = [*response_hooks, _raise_overpass_retry_status]
    request_kwargs['hooks'] = hooks
    try:
        ox.settings.use_cache = False
        ox.settings.requests_kwargs = request_kwargs
        ox.settings.overpass_rate_limit = True
        for attempt in range(retries):
            try:
                if name:
                    return ox.graph_from_place(name, network_type='drive', simplify=False)
                return ox.graph_from_bbox(gdf.total_bounds, network_type='drive', simplify=False)
            except (requests.RequestException, ResponseStatusCodeError, InsufficientResponseError) as exc:
                print(f'OSM graph download failed (attempt {attempt + 1}/{retries}): {type(exc).__name__}.')
                if attempt + 1 == retries:
                    raise RuntimeError(
                        f'Cannot download OSM graph after {retries} attempts. '
                        'The server may be overloaded; retry later.'
                    ) from exc
                wait_seconds = retry_delay * (2 ** attempt)
                print(f'Retrying in {wait_seconds:g} seconds...')
                time.sleep(wait_seconds)
    finally:
        for setting, value in previous.items():
            setattr(ox.settings, setting, value)


# Tag lookups run after the graph download and the matching: retry them longer
TAG_RETRIES, TAG_RETRY_DELAY = 6, 30


# Raw tags of OSM ways (the OSMnx graph stores oneway as a bool)
def _fetch_way_tags(osmids, *, retries=3, retry_delay=15, chunk_size=500):
    ids = sorted({int(osmid) for osmid in osmids})
    tags = {}
    for start in range(0, len(ids), chunk_size):
        chunk = ','.join(str(osmid) for osmid in ids[start:start + chunk_size])
        payload = _download_osm_roads(f'[out:json][timeout:120];way(id:{chunk});out tags;',
                                      retries=retries, retry_delay=retry_delay)
        for element in payload['elements']:
            tags[element['id']] = element.get('tags', {})
    return tags


def lines_matching(gdf, name = None, radius = 30, interp = 5,
                   *, maxspeed_unit='km/h', retries=3, retry_delay=15, cache_dir=None):
    """
    gdf: GeoDataFrame with shapely LineString geometries to match
    name (usually not used): city name to retrieve the OSM graph, example: "Paris, France"
    This function can be changed to use a polygon instead, see OSMnx reference "graph_from_polygon"
    radius:  Radius of the search circle around each linestring coordinate
    interp: Step to interpolate the graph. The smaller the interp_dist, the greater the precision and the longer the computational time.
    maxspeed_unit: unit of maxspeed values without unit, 'km/h' (default) or 'mph' (UK)
    retries: maximum graph-download attempts (default 3), stopping on success
    retry_delay: first retry wait in seconds, doubled after each failure (default 15)
    cache_dir: ignored, OSM is not cached
    """
    _ignore_cache_dir(cache_dir)
    parse_maxspeed(np.nan, maxspeed_unit)  # validate the unit before downloading
    P = _download_osm_graph(gdf, name, retries=retries, retry_delay=retry_delay)
    download_date = _download_date()

    print('Main graph loaded')

    # Get the cooresponding GeoDataFrame
    edges = ox.graph_to_gdfs(P, nodes = False)
    for column in ['name', 'highway', 'lanes', 'maxspeed']:
        if column not in edges:
            edges[column] = np.nan

    # Convert lanes to float (positive integers only)
    edges['lanes'] = edges['lanes'].map(parse_lanes).astype(float)
    # Convert speeds to km/h; non-numeric strings (like 'walk') become NaN
    edges['maxspeed'] = edges['maxspeed'].map(lambda x: parse_maxspeed(x, maxspeed_unit)).astype(float)



    # Innitialize lists to store results
    osm_match=[]
    names = []
    lanes = []
    oneway = []
    highways = []
    speeds = []

    # For each sensor geometry
    for idx in gdf.index:
        #We get the points of the iu_ac
        points = [u[::-1] for u in list(gdf.loc[idx].geometry.coords)]
        # Create BBOX
        north, east = np.max(np.array([*points]), 0)
        south, west = np.min(np.array([*points]), 0)

        # Extract road graph
        north, south, west, east = distance.enlarge_bbox(north, south, west, east, dist = 100)
        # dist is the Distance in meters indicating how much to expand the bounding box.
        bbox = box(west, south, east, north) # Used to clip the edges dataframe
        t = gpd.clip(edges, mask = bbox)
        filtr = t.index.get_level_values(0).to_list()+t.index.get_level_values(1).to_list()
        # This simplifies the matching process
        G = P.subgraph(filtr)

        # Necessary
        loc = np.mean(np.array(points), axis=0)
        # The basemap tiles of this map are never rendered
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore', message='CartoDB tiles now require an API key', category=UserWarning)
            maps = visualization.Map(location=loc, zoom_start=40)

        try :
            maps.add_graph(G)
            # Extract candidates
            G_interp, candidates = candidate.get_candidates(G, points, interp_dist=interp, closest=True, radius=radius)
            # Extract trellis DAG graph
            trellis = mpmatching_utils.create_trellis(candidates)
        except Exception as e :
            print(type(e), e)
            # No candidates
            osm_match.append(np.nan)
            names.append(np.nan)
            lanes.append(np.nan)
            oneway.append(np.nan)
            highways.append(np.nan)
            speeds.append(np.nan)
        else :
            # Perform the map-matching process
            try :
                path_prob, predecessor = mpmatching.viterbi_search(G_interp, trellis, "start", "target")
                #Get path
                path_elab = mpmatching_utils.create_path(G_interp, trellis, predecessor)
                edges_id = []
                #We get edges id
                for k in range(len(path_elab)-1):
                    edges_id.append(G_interp.edges[(path_elab[k], path_elab[k+1], 0)]['osmid'])

                # We keep the main occurence
                osmid = main_occurence(list(edges_id))

                if osmid is None :
                    # Corresponding link not found (empty list)
                    osm_match.append(np.nan)
                    names.append(np.nan)
                    lanes.append(np.nan)
                    oneway.append(np.nan)
                    highways.append(np.nan)
                    speeds.append(np.nan)
                else :
                    # Get the name and highway attribute
                    name_val, high_val, lanes_val, maxspeed = t.loc[t.osmid == osmid][[
                        'name', 'highway', 'lanes', 'maxspeed'
                    ]].values[0]
                    # Add to lists
                    names.append(name_val)
                    highways.append(high_val)
                    lanes.append(lanes_val)
                    # Oneway is read from the raw tags once all ways are matched
                    oneway.append(np.nan)
                    osm_match.append(osmid)
                    speeds.append(maxspeed)


            except Exception as e :
                print(type(e), e)
                # Error when viterbi
                osm_match.append(np.nan)
                names.append(np.nan)
                lanes.append(np.nan)
                oneway.append(np.nan)
                highways.append(np.nan)
                speeds.append(np.nan)


    # Oneway from the raw tags of the matched ways
    matched = [osmid for osmid in osm_match if not _is_missing(osmid)]
    way_tags = _fetch_way_tags(matched, retries=max(retries, TAG_RETRIES),
                               retry_delay=max(retry_delay, TAG_RETRY_DELAY))
    oneway, oneway_implied = [], []
    for osmid in osm_match:
        tags = way_tags.get(int(osmid)) if not _is_missing(osmid) else None
        if tags is None:
            oneway.append(np.nan)
            oneway_implied.append(np.nan)
        else:
            oneway.append(parse_oneway(tags.get('oneway'), tags.get('lanes:forward'), tags.get('lanes:backward')))
            oneway_implied.append(parse_oneway_implied(tags.get('oneway'), tags.get('highway'), tags.get('junction')))

    # This is to save all osmids in geographical data ref
    gdf['osm_name'] = names
    gdf['osm_type'] = highways
    gdf['osm_lanes'] = lanes
    gdf['osm_oneway'] = pd.array(oneway, dtype='boolean')
    gdf['osm_maxspeed'] = speeds
    gdf['osmid'] = osm_match
    gdf['osm_oneway_implied'] = pd.array(oneway_implied, dtype='boolean')
    # Diagnostics only exist for points_matching
    gdf['osm_nearest_distance'] = np.nan
    gdf['osm_n_candidates'] = np.nan
    gdf['importance_override'] = pd.array([pd.NA] * len(gdf), dtype='boolean')
    gdf['osm_download_date'] = download_date

    # Show information
    print('Missing match', gdf.osmid.isna().sum())
    print('...on a total of', gdf.shape[0], 'sensors')

    # Return result
    return gdf
