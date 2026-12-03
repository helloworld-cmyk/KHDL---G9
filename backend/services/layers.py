"""/layers/{clusters|lisa|graph}: Team 5 spatial layers and Team 4 graph features.

Inputs are validated first (400/404/413), then the capability loaded at startup is required (503).
clusters and lisa come from the same Team 5 file but are served as separate layers: a cluster
feature never carries LISA fields and the reverse. The graph layer comes from the Team 4 parquet,
which has no year: one feature per (city, location_id) for every valid year. Neither layer is
added to /traffic records or to /predict inputs.
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from ..config import GEOMETRY_MODES, Settings
from ..errors import ApiError, ErrorCode
from ..filters import BBox, check_choice, check_limit, check_year, parse_bbox
from ..schemas import (ClusterFeatureCollection, ClusterLayerResponse, GraphFeatureCollection, GraphLayerResponse,
                       LisaFeatureCollection, LisaLayerResponse)
from . import envelope_fields, require_capability

if TYPE_CHECKING:
    from ..loaders import DataStore

LAYER_CAPABILITY = {"clusters": "spatial", "lisa": "spatial", "graph": "graph"}
COMMON_PROPERTIES = ("city", "year", "location_id", "metric_type", "value", "data_kind", "flow_scope",
                     "quality_flags", "lon", "lat")
GRAPH_PROPERTIES = ("city", "location_id", "betweenness_length", "betweenness_time", "betweenness_local_2km",
                    "betweenness_local_5km", "degree_avg", "closeness_avg", "intersection_density_300m",
                    "graph_match_status", "direction_mode", "lon", "lat")
LAYER_RESPONSE = {"clusters": ClusterLayerResponse, "lisa": LisaLayerResponse, "graph": GraphLayerResponse}
CACHE_SIZE = 256
_CACHE_LOCK = threading.Lock()  # requests run in a thread pool and share store.layer_cache


def _cluster_properties(source: dict) -> dict:
    return {**{k: source[k] for k in COMMON_PROPERTIES}, "cluster_id": source["cluster_id"],
            "cluster_method": source["cluster_method"], "imputed_any": source["imputed_any"]}


def _lisa_properties(source: dict) -> dict:
    return {**{k: source[k] for k in COMMON_PROPERTIES}, "lisa_quadrant": source["lisa_quadrant"],
            "lisa_p_value": source["lisa_p_value"], "lisa_q_value": source["lisa_q_value"],
            "significance": source["lisa_significant"]}


def _inside(feature: dict, bbox: BBox | None) -> bool:
    return bbox is None or (bbox.min_lon <= feature["lon"] <= bbox.max_lon
                            and bbox.min_lat <= feature["lat"] <= bbox.max_lat)


def spatial_collection(layers: dict, layer_type: str, city: str, year: int, bbox: BBox | None,
                       limit: int) -> tuple[ClusterFeatureCollection | LisaFeatureCollection, int, bool]:
    """Features of one city and year: filter by bbox, sort by location_id, cut at limit."""
    source = layers.get((city, year))
    if source is None:
        available = [{"city": c, "year": y} for c, y in sorted(layers)]
        raise ApiError(ErrorCode.NOT_FOUND, f"no {layer_type} layer for {city} {year}",
                       {"city": city, "year": year, "available": available})
    selected = sorted((f for f in source if _inside(f, bbox)), key=lambda f: f["location_id"])
    total, head = len(selected), selected[:limit]
    mapper = _cluster_properties if layer_type == "clusters" else _lisa_properties
    features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [f["lon"], f["lat"]]},
                 "properties": mapper(f)} for f in head]
    model = ClusterFeatureCollection if layer_type == "clusters" else LisaFeatureCollection
    return model(features=features), total, total > len(head)


def graph_collection(features: dict, city: str, bbox: BBox | None,
                     limit: int) -> tuple[GraphFeatureCollection, int, bool]:
    """Team 4 features of one city: filter by bbox, sort by location_id, cut at limit.

    The artifact has one row per (city, location_id) and no year, so the same features are
    returned for every valid year and a row is never multiplied.
    """
    source = features.get(city)
    if source is None:
        raise ApiError(ErrorCode.NOT_FOUND, f"no graph layer for {city}",
                       {"city": city, "available": sorted(features)})
    selected = sorted((f for f in source if _inside(f, bbox)), key=lambda f: f["location_id"])
    total, head = len(selected), selected[:limit]
    out = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [f["lon"], f["lat"]]},
            "properties": {k: f[k] for k in GRAPH_PROPERTIES}} for f in head]
    return GraphFeatureCollection(features=out), total, total > len(head)


def get_layer(store: DataStore, settings: Settings, layer_type: str, city: str, year: int,
              bbox: str | None, limit: int, geometry_mode: str
              ) -> ClusterLayerResponse | LisaLayerResponse | GraphLayerResponse:
    check_year(year)
    check_limit(limit)
    check_choice("geometry_mode", geometry_mode, GEOMETRY_MODES)
    box = parse_bbox(bbox)
    store.city_frame(city)
    require_capability(store, LAYER_CAPABILITY[layer_type])

    # Team 5 features are representative points, so geometry_mode=full returns the same Point.
    # Team 4 features do not depend on the year, so their cache key drops it.
    key = (layer_type, city, None if layer_type == "graph" else year, box, limit)
    cached = store.layer_cache.get(key)
    if cached is None:
        if layer_type == "graph":
            cached = graph_collection(store.artifacts["graph_features"], city, box, limit)
        else:
            cached = spatial_collection(store.artifacts["spatial_layers"], layer_type, city, year, box, limit)
        with _CACHE_LOCK:
            if len(store.layer_cache) >= CACHE_SIZE:
                store.layer_cache.pop(next(iter(store.layer_cache)), None)
            store.layer_cache[key] = cached
    collection, total, truncated = cached
    return LAYER_RESPONSE[layer_type](**envelope_fields(), data=collection, total=total,
                                      returned=len(collection.features), truncated=truncated)
