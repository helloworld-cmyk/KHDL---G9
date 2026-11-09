from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from . import model_response
from ..config import Settings
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_settings, get_store
from ..schemas import EdaResponse, FlowScope, TemporalResponse
from ..services.statistics import get_eda, get_temporal

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/eda", response_model=EdaResponse, summary="Team 2 statistics by osm_type",
            description="Rows of outputs/eda/eda_summary.json (`by_city_road_type`) for one city, in the "
                        "file order (metric_type, flow_scope, osm_type). 404 not_found with the available "
                        "cities when Team 2 has no statistics for the city (modelled and proxy cities are "
                        "left out by Team 2).",
            responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                                      ErrorCode.ARTIFACT_UNAVAILABLE))
def eda(
    city: Annotated[str, Query(examples=["London"])],
    metric_type: Annotated[str | None, Query()] = None,
    flow_scope: Annotated[FlowScope | None, Query()] = None,
    store: DataStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
):
    return model_response(get_eda(store, settings, city, metric_type, flow_scope))


@router.get("/temporal", response_model=TemporalResponse,
            summary="PROVISIONAL: Team 3 yearly series, trend and Theil-Sen",
            responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND,
                                      ErrorCode.LOCATION_NOT_FOUND, ErrorCode.ARTIFACT_UNAVAILABLE))
def temporal(
    city: Annotated[str, Query(examples=["London"])],
    location_id: Annotated[str | None, Query()] = None,
    metric_type: Annotated[str | None, Query()] = None,
    store: DataStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> TemporalResponse:
    return get_temporal(store, settings, city, location_id, metric_type)
