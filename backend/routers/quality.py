from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from . import model_response
from ..config import DEFAULT_LIMIT, MAX_LIMIT
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_store
from ..schemas import MucTinCay, QualityCitiesResponse, QualityStationsResponse
from ..services.quality import get_quality_cities, get_quality_stations

router = APIRouter(prefix="/quality", tags=["quality (F5)"])


@router.get("/stations", response_model=QualityStationsResponse,
            summary="F5: station quality review of one city as GeoJSON points (PROVISIONAL)",
            description="Rows of outputs/quality/station_review.parquet (plan 7.1), sorted by year then "
                        "location_id. muc_tin_cay chua_du_thong_tin means 'not enough information', not "
                        "'trusted'. 404 not_found with the available cities when the artifact has none.",
            responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                                      ErrorCode.LIMIT_TOO_LARGE, ErrorCode.ARTIFACT_UNAVAILABLE))
def quality_stations(
    city: Annotated[str, Query(examples=["Zurich"])],
    year: Annotated[int | None, Query(examples=[2025])] = None,
    muc_tin_cay: Annotated[MucTinCay | None, Query()] = None,
    can_kiem_tra: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(description=f"1..{MAX_LIMIT}")] = DEFAULT_LIMIT,
    store: DataStore = Depends(get_store),
):
    return model_response(get_quality_stations(store, city, year, muc_tin_cay, can_kiem_tra, limit))


@router.get("/cities", response_model=QualityCitiesResponse,
            summary="F5: review summary per city and year (PROVISIONAL)",
            description="Rows of outputs/quality/city_review.csv, every column but data_version as written, "
                        "sorted by city then year.",
            responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.ARTIFACT_UNAVAILABLE))
def quality_cities(
    year: Annotated[int | None, Query(examples=[2025])] = None,
    store: DataStore = Depends(get_store),
):
    return model_response(get_quality_cities(store, year))
