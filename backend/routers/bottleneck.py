from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from . import model_response
from ..config import DEFAULT_LIMIT, MAX_LIMIT
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_store
from ..schemas import BottleneckCutsResponse, BottleneckNodesResponse, BottleneckStationsResponse
from ..services.bottleneck import get_bottleneck_cuts, get_bottleneck_nodes, get_bottleneck_stations

router = APIRouter(prefix="/bottleneck", tags=["bottleneck (F8)"])
ERRORS = error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                         ErrorCode.LIMIT_TOO_LARGE, ErrorCode.ARTIFACT_UNAVAILABLE)


@router.get("/stations", response_model=BottleneckStationsResponse,
            summary="F8: V/C at counting stations, optionally recomputed for one K (PROVISIONAL)",
            description="Rows of outputs/bottleneck/vc_stations.parquet (plan 7.3), sorted by year then "
                        "vc_rank_city. With k, V/C and peak flows are scaled by k / K of each row (V/C is "
                        "proportional to K) and ranks are redone per year.",
            responses=ERRORS)
def bottleneck_stations(
    city: Annotated[str, Query(examples=["Zurich"])],
    year: Annotated[int | None, Query(examples=[2025])] = None,
    k: Annotated[float | None, Query(gt=0, le=1, description="Peak hour share, 0 < k <= 1 (e.g. 0.1)")] = None,
    limit: Annotated[int, Query(description=f"1..{MAX_LIMIT}")] = DEFAULT_LIMIT,
    store: DataStore = Depends(get_store),
):
    return model_response(get_bottleneck_stations(store, city, year, k, limit))


@router.get("/cuts", response_model=BottleneckCutsResponse,
            summary="F8: elements of the minimum cuts (PROVISIONAL)",
            description="Rows of outputs/bottleneck/cuts.parquet with their geometry, sorted by zone pair, "
                        "variant and cut.",
            responses=ERRORS)
def bottleneck_cuts(
    city: Annotated[str, Query(examples=["Vienna"])],
    bien_the: Annotated[Literal["chi_doan", "co_nut"] | None, Query()] = None,
    limit: Annotated[int, Query(description=f"1..{MAX_LIMIT}")] = DEFAULT_LIMIT,
    store: DataStore = Depends(get_store),
):
    return model_response(get_bottleneck_cuts(store, city, bien_the, limit))


@router.get("/nodes", response_model=BottleneckNodesResponse,
            summary="F8 M3: signalised nodes and hidden bottlenecks (PROVISIONAL)",
            description="Rows of outputs/bottleneck/nodes.parquet, highest Y first.",
            responses=ERRORS)
def bottleneck_nodes(
    city: Annotated[str, Query(examples=["Paris"])],
    limit: Annotated[int, Query(description=f"1..{MAX_LIMIT}")] = DEFAULT_LIMIT,
    store: DataStore = Depends(get_store),
):
    return model_response(get_bottleneck_nodes(store, city, limit))
