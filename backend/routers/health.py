from __future__ import annotations

from fastapi import APIRouter, Depends

from . import model_response
from ..loaders import DataStore, get_pipeline_status, get_store
from ..schemas import HealthResponse
from ..services.metadata import build_health
from ..services.pipeline import PipelineStatusReader, health_fields

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse,
            summary="Service status, loaded data, capabilities and latest pipeline run")
def health(store: DataStore = Depends(get_store),
           pipeline: PipelineStatusReader = Depends(get_pipeline_status)):
    return model_response(build_health(store, health_fields(pipeline)))
