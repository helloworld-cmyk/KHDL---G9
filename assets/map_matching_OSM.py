##################
### Librairies ###
##################

import warnings
warnings.filterwarnings('ignore')

# Classics
import pandas as pd
import geopandas as gpd
import numpy as np
from tqdm import tqdm
import requests
import hashlib
import json
import time
from pathlib import Path

# OSMnx
import osmnx as ox
from osmnx._errors import InsufficientResponseError, ResponseStatusCodeError
ox.settings.log_console = False
# Select useful tags
ox.settings.useful_tags_way = ['name', 'highway', 'lanes', 'oneway', 'maxspeed',  'lanes:backward', 'lanes:forward']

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


def _download_osm_roads(query, cache_dir='.osm_cache/points', retries=3, retry_delay=15):
    """Download a complete Overpass response, optionally reusing a query-specific cache."""
    retries, retry_delay = _validate_download_options(retries, retry_delay)
    cache_file = None
    if cache_dir is not None:
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / (hashlib.sha256(query.encode()).hexdigest() + '.json')
        if cache_file.exists():
            try:
                payload = json.loads(cache_file.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                payload = None
            if isinstance(payload, dict) and isinstance(payload.get('elements'), list) and not payload.get('remark'):
                print('Using cached OSM roads.')
                return payload

    headers = {
        'User-Agent': 'khdl_n9/1.0 (academic traffic dataset processing; Python requests)',
        'Accept': 'application/json',
    }
    download_errors = []
    endpoints = (
        'https://overpass-api.de/api/interpreter',
        'https://overpass.private.coffee/api/interpreter',
    )
    # retries is the total request limit across endpoints; return immediately on success.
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
            if cache_file is not None:
                temporary = cache_file.with_suffix('.tmp')
                temporary.write_text(json.dumps(payload), encoding='utf-8')
                temporary.replace(cache_file)
            return payload
    raise RuntimeError('Cannot download OSM roads. ' + ' | '.join(download_errors))

def points_matching(gdf, start_radius = 3, increase_radius = 3, threshold_radius = 20,
                    *, cache_dir='.osm_cache/points', tile_size=None, retries=3, retry_delay=15):
    """
    gdf: GeoDataFrame with shapely Points geometries to match
    start_radius: float (in meters) to search nodes in OSM networks
    increase_radius: float (meters) to add recursively to the previous search radius
    threshold_radius: float (meters) limit to the searched perimeter
    cache_dir: local response cache (default .osm_cache/points); None disables it
    tile_size: optional maximum query box width/height in degrees (EPSG:4326)
    retries: maximum total number of download attempts per query across servers (default 3)
    retry_delay: first retry wait in seconds, doubled after each failure (default 15)
    """

    # Intialize results list
    closest_roads, highways, distances, lanes, oneway, speeds, osmids = list(), list(), list(), list(), list(), list(), list()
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
            payload = _download_osm_roads(query, cache_dir=cache_dir, retries=retries, retry_delay=retry_delay)
            for road in payload['elements']:
                roads[road['id']] = road
    if not roads:
        raise ValueError('No OSM roads returned. Check the input bounds and CRS.')

    # Treat response
    if roads:
        # Retrieve elements
        gdf_city = pd.json_normalize(list(roads.values()))
        # Transform geometries
        gdf_city['geometry'] = gdf_city.geometry.apply(lambda x : LineString([(d['lon'], d['lat']) for d in x]))
        # Create GeoDataFrame and retrieve useful features
        gdf_city = gpd.GeoDataFrame(gdf_city[['tags.highway', 'tags.name', 'tags.lanes', 'tags.maxspeed',
                                              'tags.oneway', 'tags.lanes:backward', 'tags.lanes:forward',
                                              'id', 'geometry']],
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
                'id':'osmid'
                    }, inplace = True)
        print('City downloaded')

        # Convert lanes to float
        gdf_city.loc[gdf_city.lanes.notna(), 'lanes'] = gdf_city.loc[gdf_city.lanes.notna(), 'lanes'].apply(lambda s : float("".join([ele for ele in s if ele.isdigit()])))
        gdf_city['lanes'] = gdf_city.lanes.astype(float)
        if gdf_city['maxspeed'].dropna().values[0][-3:] == 'mph' :
            # Happens in the UK
            gdf_city['maxspeed'] = gdf_city['maxspeed'].apply(lambda x: str(x).split(' ')[0]) # Take only the value
            gdf_city['maxspeed'] = pd.to_numeric(gdf_city['maxspeed'], errors='coerce') # Convert to float if possible
            gdf_city['maxspeed'] = gdf_city['maxspeed'] * miles_to_km # Convert to km
        else :
            # Convert to float directly
            gdf_city['maxspeed'] = pd.to_numeric(gdf_city['maxspeed'], errors='coerce')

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

            # Assign distance metric
            # (Change the crs to 6933 to get results in meter, otherwise the distance values are likely incorrect)
            gdf_edges["distance"] = gdf_edges.to_crs(epsg=6933).geometry.distance(
                gpd.GeoSeries(point, crs = 'epsg:4326').to_crs(epsg=6933).values[0]
            )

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
            if closest_edge["oneway"] :
                oneway.append(closest_edge["oneway"])
            else : # It is nan
                if closest_edge["lanes:backward"].notna() & closest_edge["lanes:forward"].notna() :
                    oneway.append(False) # We have likely two flow directions
                else :
                    oneway.append(np.nan)
            # Convert to boolean
            oneway = [True if k=="yes" else False if k=="no" else k for k in oneway]

        else : # Found no OSM ways within the requested polygon.
            print('Value Error - No roads found nearby current index')
            closest_roads.append(np.nan)
            highways.append(np.nan)
            lanes.append(np.nan)
            oneway.append(np.nan)
            distances.append(np.nan)
            speeds.append(np.nan)
            osmids.append(np.nan)

    # Update results in the gdf
    gdf['osm_name'] = closest_roads
    gdf['osm_type'] = highways
    gdf['osm_lanes'] = lanes
    gdf['osm_oneway'] = oneway
    gdf['osm_distance'] = distances
    gdf['osm_maxspeed'] = speeds
    gdf['osmid'] = osmids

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


def _raise_overpass_retry_status(response, *args, **kwargs):
    """Let our bounded retry loop handle statuses OSMnx otherwise retries recursively."""
    url = response.url.split('?', 1)[0].rstrip('/')
    if url.endswith('/interpreter') and response.status_code in (429, 504):
        response.raise_for_status()
    return response


def _download_osm_graph(gdf, name=None, *, cache_dir='.osm_cache/lines', retries=3, retry_delay=15):
    """Download the graph with cached responses and bounded retry/backoff."""
    retries, retry_delay = _validate_download_options(retries, retry_delay)
    previous = {
        'use_cache': ox.settings.use_cache,
        'cache_folder': ox.settings.cache_folder,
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
        ox.settings.use_cache = cache_dir is not None
        if cache_dir is not None:
            ox.settings.cache_folder = str(Path(cache_dir))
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
                        'The server may be overloaded; retry later. '
                        'Successful responses remain cached.'
                    ) from exc
                wait_seconds = retry_delay * (2 ** attempt)
                print(f'Retrying in {wait_seconds:g} seconds...')
                time.sleep(wait_seconds)
    finally:
        for setting, value in previous.items():
            setattr(ox.settings, setting, value)


def lines_matching(gdf, name = None, radius = 30, interp = 5,
                   *, cache_dir='.osm_cache/lines', retries=3, retry_delay=15):
    """
    gdf: GeoDataFrame with shapely LineString geometries to match
    name (usually not used): city name to retrieve the OSM graph, example: "Paris, France"
    This function can be changed to use a polygon instead, see OSMnx reference "graph_from_polygon"
    radius:  Radius of the search circle around each linestring coordinate
    interp: Step to interpolate the graph. The smaller the interp_dist, the greater the precision and the longer the computational time.
    cache_dir: OSMnx response cache (default .osm_cache/lines); None disables it
    retries: maximum graph-download attempts (default 3), stopping on success
    retry_delay: first retry wait in seconds, doubled after each failure (default 15)
    """
    P = _download_osm_graph(gdf, name, cache_dir=cache_dir, retries=retries, retry_delay=retry_delay)

    print('Main graph loaded')

    # Get the cooresponding GeoDataFrame
    edges = ox.graph_to_gdfs(P, nodes = False)

    # OSM lane tags may be missing or non-numeric (for example, '2 x 2').
    # Keep these roads and leave ambiguous lane counts as NaN.
    for column in ['lanes', 'lanes:forward', 'lanes:backward']:
        edges[column] = pd.to_numeric(edges.get(column, np.nan), errors='coerce')
    # Replaces non-numeric strings (like 'walk') with NaN
    edges['maxspeed'] = pd.to_numeric(edges['maxspeed'], errors='coerce')
    # edges['maxspeed'] = edges['maxspeed'].astype(float)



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
                    name_val, high_val, lanes_val, oneway_val, laneback_val, lanefor_val, maxspeed = t.loc[t.osmid == osmid][[
                        'name', 'highway', 'lanes', 'oneway', 'lanes:backward', 'lanes:forward', 'maxspeed'
                    ]].values[0]
                    # Add to lists
                    names.append(name_val)
                    highways.append(high_val)
                    lanes.append(lanes_val)
                    oneway.append(oneway_val if oneway_val else False if not np.isnan(laneback_val) | np.isnan(lanefor_val) else np.nan)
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


    # This is to save all osmids in geographical data ref
    gdf['osm_name'] = names
    gdf['osm_type'] = highways
    gdf['osm_lanes'] = lanes
    gdf['osm_oneway'] = oneway
    gdf['osm_maxspeed'] = speeds
    gdf['osmid'] = osm_match

    # Show information
    print('Missing match', gdf.osmid.isna().sum())
    print('...on a total of', gdf.shape[0], 'sensors')

    # Return result
    return gdf
