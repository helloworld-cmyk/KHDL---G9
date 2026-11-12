"""/predict with the Team 6 pipeline.

Without model_pipeline.joblib and model_schema.json every request gets 503 model_not_loaded.
The endpoint opens only after model_schema.json is read and validated and the pipeline is
loaded as delivered (stage 6).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..config import Settings
from ..schemas import PredictRequest, PredictResponse
from . import require_capability

if TYPE_CHECKING:
    from ..loaders import DataStore


def predict(store: DataStore, settings: Settings, body: PredictRequest) -> PredictResponse:
    require_capability(store, "predict")
    raise NotImplementedError("the Team 6 pipeline is integrated in stage 6")
