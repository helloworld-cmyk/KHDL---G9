from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from . import model_response
from ..config import PLACEMENT_DEFAULT_K, PLACEMENT_MAX_K, PLACEMENT_MAX_N, PLACEMENT_MIN_DISTANCE_KM
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_store
from ..schemas import PlacementAllocationResponse, PlacementCandidatesResponse
from ..services.placement import get_placement_allocation, get_placement_candidates

router = APIRouter(prefix="/placement", tags=["placement (F2)"])
ERRORS = error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                         ErrorCode.ARTIFACT_UNAVAILABLE)


@router.get("/allocation", response_model=PlacementAllocationResponse,
            summary="F2 part 1: counters to add per road tier (PROVISIONAL)",
            description="outputs/placement/allocation.csv (plan 7.2). With n, the allocation is recomputed for "
                        "that budget from W_h, S_h, n_h (incremental Neyman, tiers under 2 counters first); "
                        "the n_nen_them always sum to n.",
            responses=ERRORS)
def placement_allocation(
    city: Annotated[str, Query(examples=["Vienna"])],
    n: Annotated[int | None, Query(ge=0, le=PLACEMENT_MAX_N, description=f"Budget 0..{PLACEMENT_MAX_N}")] = None,
    store: DataStore = Depends(get_store),
):
    return model_response(get_placement_allocation(store, city, n))


@router.get("/candidates", response_model=PlacementCandidatesResponse,
            summary="F2 part 2: suggested segments re-ranked by weight (PROVISIONAL)",
            description="outputs/placement/candidates.parquet re-ranked by the weighted mean of the three "
                        f"component scores, keeping {PLACEMENT_MIN_DISTANCE_KM:g} km between selected segments.",
            responses=ERRORS)
def placement_candidates(
    city: Annotated[str, Query(examples=["Vienna"])],
    k: Annotated[int, Query(ge=1, le=PLACEMENT_MAX_K, description="Segments to suggest")] = PLACEMENT_DEFAULT_K,
    w_dac_trung: Annotated[float, Query(ge=0, description="Weight of khoang_trong_dac_trung")] = 1.0,
    w_dia_ly: Annotated[float, Query(ge=0, description="Weight of khoang_trong_dia_ly")] = 1.0,
    w_bat_dinh: Annotated[float, Query(ge=0, description="Weight of bat_dinh")] = 1.0,
    store: DataStore = Depends(get_store),
):
    return model_response(get_placement_candidates(store, city, k, w_dac_trung, w_dia_ly, w_bat_dinh))
