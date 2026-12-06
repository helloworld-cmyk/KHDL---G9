from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from . import model_response
from ..config import DEFAULT_LIMIT, MAX_LIMIT, NETWORK_MAX_LIMIT, Settings
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_settings, get_store
from ..schemas import GeometryMode, LayerResponse, LayerType, NetworkAadtResponse
from ..services.layers import get_layer
from ..services.network import get_network_aadt

router = APIRouter(tags=["layers"])


# Declared before /layers/{layer_type}, which would otherwise take "network-aadt" as a layer type.
@router.get(
    "/layers/network-aadt", response_model=NetworkAadtResponse,
    summary="F1: predicted AADT with 80% interval on every edge of the road network (PROVISIONAL)",
    description="outputs/network_aadt/<city>.parquet (plan 7.8), one feature per edge, highest predicted_aadt "
                "first (ties by edge_id), out-of-scope edges last, so a limit keeps the main roads. "
                "Edges of road types with too few counters have trong_pham_vi=false and null predictions. "
                "bbox keeps the edges whose geometry overlaps it.",
    responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                              ErrorCode.LIMIT_TOO_LARGE, ErrorCode.ARTIFACT_UNAVAILABLE),
)
def network_aadt(
    city: Annotated[str, Query(examples=["Vienna"])],
    bbox: Annotated[str | None, Query(description="min_lon,min_lat,max_lon,max_lat (EPSG:4326)")] = None,
    limit: Annotated[int, Query(description=f"1..{NETWORK_MAX_LIMIT}")] = DEFAULT_LIMIT,
    store: DataStore = Depends(get_store),
):
    return model_response(get_network_aadt(store, city, bbox, limit))


@router.get(
    "/layers/{layer_type}", response_model=LayerResponse,
    summary="clusters / LISA (Team 5) or graph centrality (Team 4) as GeoJSON",
    description="clusters and lisa: Team 5 points (EPSG:4326), one feature per location and year, sorted by "
                "location_id. graph: Team 4 road-segment features, one feature per location for every valid "
                "year (the artifact has no year). geometry_mode=full returns the same Point. 404 not_found "
                "with the available city/year pairs (graph: cities) when the layer has no data for the request.",
    responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                              ErrorCode.LIMIT_TOO_LARGE, ErrorCode.ARTIFACT_UNAVAILABLE),
)
def layer(
    layer_type: Annotated[LayerType, Path()],
    city: Annotated[str, Query(examples=["London"])],
    year: Annotated[int, Query(examples=[2025])],
    bbox: Annotated[str | None, Query(description="min_lon,min_lat,max_lon,max_lat (EPSG:4326)")] = None,
    limit: Annotated[int, Query(description=f"1..{MAX_LIMIT}")] = DEFAULT_LIMIT,
    geometry_mode: Annotated[GeometryMode, Query()] = "point",
    store: DataStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
):
    return model_response(get_layer(store, settings, layer_type, city, year, bbox, limit, geometry_mode))
