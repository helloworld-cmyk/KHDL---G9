from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..config import DEFAULT_LIMIT, MAX_LIMIT, YEAR_MAX, YEAR_MIN
from ..errors import ErrorCode, error_responses
from ..filters import build_traffic_filters
from . import model_response
from ..loaders import DataStore, get_store
from ..schemas import FlowScope, GeometryMode, TrafficResponse
from ..services.traffic import get_traffic

router = APIRouter(tags=["traffic"])


@router.get(
    "/traffic", response_model=TrafficResponse,
    summary="Traffic records of one city (layer 2), sorted by the logical key",
    responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND,
                              ErrorCode.LIMIT_TOO_LARGE, ErrorCode.ARTIFACT_UNAVAILABLE),
)
def traffic(
    city: Annotated[str, Query(description="City name as in /cities", examples=["London"])],
    year: Annotated[int | None, Query(description=f"{YEAR_MIN}..{YEAR_MAX}")] = None,
    metric_type: Annotated[str | None, Query(description="Exact metric_type, e.g. AADT, AAWT, TR_AADT")] = None,
    flow_scope: Annotated[FlowScope | None, Query()] = None,
    ml_only: Annotated[bool, Query(description="Only rows with ml_label_ok = true")] = False,
    coverage_ok: Annotated[bool, Query(
        description="Only rows with months_covered null (provider annual figure) or >= 9")] = False,
    bbox: Annotated[str | None, Query(
        description="min_lon,min_lat,max_lon,max_lat (EPSG:4326), tested on the representative point")] = None,
    geometry_mode: Annotated[GeometryMode, Query(
        description="point: lon/lat only; full: GeoJSON geometry and all columns")] = "point",
    limit: Annotated[int, Query(description=f"1..{MAX_LIMIT}; above {MAX_LIMIT} -> 413")] = DEFAULT_LIMIT,
    store: DataStore = Depends(get_store),
):
    filters = build_traffic_filters(
        city=city, year=year, metric_type=metric_type, flow_scope=flow_scope, ml_only=ml_only,
        coverage_ok=coverage_ok, bbox=bbox, geometry_mode=geometry_mode, limit=limit,
        known_metric_types=store.metric_types,
    )
    return model_response(get_traffic(store, filters))
