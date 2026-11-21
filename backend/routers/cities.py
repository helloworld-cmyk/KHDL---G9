from __future__ import annotations

from fastapi import APIRouter, Depends

from ..errors import ErrorCode, error_responses
from . import model_response
from ..loaders import DataStore, get_store
from ..schemas import CitiesResponse
from ..services.metadata import list_cities

router = APIRouter(tags=["metadata"])


@router.get("/cities", response_model=CitiesResponse, summary="The 35 cities with their metadata",
            responses=error_responses(ErrorCode.ARTIFACT_UNAVAILABLE))
def cities(store: DataStore = Depends(get_store)):
    return model_response(list_cities(store))
