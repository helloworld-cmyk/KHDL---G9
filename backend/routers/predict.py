from __future__ import annotations

from fastapi import APIRouter, Depends

from ..config import Settings
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_settings, get_store
from ..schemas import PredictRequest, PredictResponse
from ..services.prediction import predict as run_prediction

router = APIRouter(tags=["predict"])


@router.post("/predict", response_model=PredictResponse,
             summary="PROVISIONAL: AADT prediction with the Team 6 pipeline",
             responses=error_responses(ErrorCode.INVALID_PREDICTION_INPUT, ErrorCode.MODEL_NOT_LOADED))
def predict(
    body: PredictRequest,
    store: DataStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> PredictResponse:
    return run_prediction(store, settings, body)
