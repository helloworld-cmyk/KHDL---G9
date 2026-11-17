from __future__ import annotations

from fastapi import APIRouter, Depends

from ..config import Settings
from ..errors import ErrorCode, error_responses
from ..loaders import DataStore, get_settings, get_store
from ..schemas import PredictRequest, PredictResponse
from ..services.prediction import predict as run_prediction

router = APIRouter(tags=["predict"])


@router.post("/predict", response_model=PredictResponse,
             summary="AADT prediction with the Team 6 model",
             description="Body: the ten model inputs. model_schema.json may require an optional field (422) "
                         "and declares the training domain; values outside it are predicted with "
                         "out_of_domain=true and a warning.",
             responses=error_responses(ErrorCode.INVALID_PREDICTION_INPUT, ErrorCode.MODEL_NOT_LOADED))
def predict(
    body: PredictRequest,
    store: DataStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> PredictResponse:
    return run_prediction(store, settings, body)
