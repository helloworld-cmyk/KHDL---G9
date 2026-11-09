from __future__ import annotations

from fastapi import APIRouter, Depends

from . import model_response
from ..loaders import DataStore, get_store
from ..schemas import HealthResponse
from ..services.metadata import build_health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse,
            summary="Service status, loaded data and capabilities")
def health(store: DataStore = Depends(get_store)):
    return model_response(build_health(store))
