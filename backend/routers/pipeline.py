from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from . import model_response
from ..config import PIPELINE_RUNS_DEFAULT_LIMIT, PIPELINE_RUNS_MAX_LIMIT
from ..errors import ErrorCode, error_responses
from ..loaders import get_pipeline_status
from ..schemas import PipelineRunsResponse
from ..services.pipeline import PipelineStatusReader, list_runs

router = APIRouter(tags=["pipeline"])


@router.get("/pipeline/runs", response_model=PipelineRunsResponse,
            summary="Pipeline runs from pipeline_history.jsonl, newest first",
            description="Empty list with total=0 before the first run. 503 when the history file "
                        "exists but cannot be read or does not match plan 3B.4.",
            responses=error_responses(ErrorCode.INVALID_FILTER, ErrorCode.ARTIFACT_UNAVAILABLE))
def pipeline_runs(
    limit: Annotated[int, Query(ge=1, le=PIPELINE_RUNS_MAX_LIMIT,
                                description=f"1..{PIPELINE_RUNS_MAX_LIMIT}")] = PIPELINE_RUNS_DEFAULT_LIMIT,
    pipeline: PipelineStatusReader = Depends(get_pipeline_status),
):
    return model_response(list_runs(pipeline, limit))
