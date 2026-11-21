from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from . import model_response
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_store
from ..schemas import CityContextResponse
from ..services.context import get_city_context

router = APIRouter(prefix="/context", tags=["context"])


@router.get("/cities", response_model=CityContextResponse,
            summary="City context by year next to the traffic index (PROVISIONAL)",
            description="Rows of city_year_context.csv (plan 3B.9): fuel prices, vehicles, population, GDP, "
                        "NO2, weather; empty cells are null. traffic_index comes from the temporal artifacts of "
                        "the same release. Without `city`, every city of the file.",
            responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.CITY_NOT_FOUND, ErrorCode.NOT_FOUND,
                                      ErrorCode.ARTIFACT_UNAVAILABLE))
def city_context(
    city: Annotated[str | None, Query(examples=["Vienna"])] = None,
    store: DataStore = Depends(get_store),
):
    return model_response(get_city_context(store, city))
