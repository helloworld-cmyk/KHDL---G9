"""/predict with the Team 6 model: outputs/ml/model_pipeline.joblib and model_schema.json.

The body becomes the model input the way assets/train_traffic_model.py prepares its training rows
(load_training_data): text inputs as str with a missing value as "Unknown", osm_oneway_implied as
"yes"/"no"/"Unknown", numbers as float with a missing value as NaN (the pipeline imputes the
training median). The prediction is 10 ** (predicted log10 AADT) times the Duan smearing factor of
the bundle, as in that script.

model_schema.json declares the training domain: a field it marks required must be given (422);
a value outside `allowed` or [min, max] is still predicted, with out_of_domain=true and a warning.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, Mapping, Sequence

import numpy as np
import pandas as pd

from ..config import Settings
from ..errors import ApiError, ErrorCode
from ..schemas import PredictionResult, PredictRequest, PredictResponse
from . import envelope_fields, require_capability

if TYPE_CHECKING:
    from ..loaders import DataStore, ModelBundle, ModelSchema

logger = logging.getLogger("backend")

MISSING_LEVEL = "Unknown"
BOOL_LEVELS = {True: "yes", False: "no"}
DISCLAIMER = ("Statistical association learned from observed AADT, valid inside the training domain; "
              "not the causal effect of changing a road attribute.")


def model_input(values: Mapping[str, Any], schema: ModelSchema, features: Sequence[str]) -> pd.DataFrame:
    """One pipeline input row, in the column order of the bundle."""
    row: dict[str, Any] = {}
    for name in features:
        kind, value = schema.fields[name].type, values.get(name)
        if kind == "bool":
            row[name] = MISSING_LEVEL if value is None else BOOL_LEVELS[bool(value)]
        elif kind == "str":
            row[name] = MISSING_LEVEL if value is None else str(value)
        else:
            row[name] = math.nan if value is None else float(value)
    return pd.DataFrame([row], columns=list(features))


def predict_aadt(bundle: ModelBundle, frame: pd.DataFrame) -> float:
    """vehicles/day of the first row: 10 ** predicted log10(AADT) x smearing factor, never negative.
    May return NaN or Inf when the pipeline does; the caller checks."""
    log_value = float(bundle.pipeline.predict(frame)[0])
    with np.errstate(over="ignore"):
        value = float(np.power(10.0, log_value)) * bundle.smearing_factor
    return value if math.isnan(value) else max(value, 0.0)


def _range(low: float | None, high: float | None) -> str:
    return f"[{'-inf' if low is None else f'{low:g}'}, {'inf' if high is None else f'{high:g}'}]"


def check_domain(values: Mapping[str, Any], schema: ModelSchema) -> tuple[bool, list[str]]:
    """(out_of_domain, warnings) of a body against model_schema.json.

    Raises ApiError 422 naming every field the schema requires but the body leaves null.
    """
    missing_required: list[str] = []
    warnings: list[str] = []
    out_of_domain = False
    for name, spec in schema.fields.items():
        value = values.get(name)
        if value is None:
            if spec.required:
                missing_required.append(name)
            elif spec.type in ("int", "float"):
                warnings.append(f"missing: {name} not given, the model imputes its training median")
            else:
                warnings.append(f"missing: {name} not given, sent to the model as '{MISSING_LEVEL}'")
            continue
        if spec.allowed is not None and value not in spec.allowed:
            out_of_domain = True
            warnings.append(f"out_of_domain: {name}={value!r} was not seen in training")
        if (spec.min is not None and value < spec.min) or (spec.max is not None and value > spec.max):
            out_of_domain = True
            warnings.append(f"out_of_domain: {name}={value:g} is outside the training range "
                            f"{_range(spec.min, spec.max)}")
    if missing_required:
        raise ApiError(ErrorCode.INVALID_PREDICTION_INPUT, "fields required by model_schema.json are missing",
                       {"errors": [{"loc": ["body", name], "msg": "required by model_schema.json",
                                    "type": "missing"} for name in missing_required]})
    return out_of_domain, warnings


def model_schema_document(store: DataStore) -> dict[str, Any]:
    """model_schema.json of the model being served, as delivered (plan v3.2, 3B.6)."""
    require_capability(store, "predict")
    return store.artifacts["model_schema"].document


def predict(store: DataStore, settings: Settings, body: PredictRequest) -> PredictResponse:
    require_capability(store, "predict")
    bundle: ModelBundle = store.artifacts["model_pipeline"]
    schema: ModelSchema = store.artifacts["model_schema"]
    values = body.model_dump()
    out_of_domain, warnings = check_domain(values, schema)
    if schema.data_version != store.data_fingerprint:
        warnings.append(f"data_version: the model was trained on data {schema.data_version}, "
                        f"the API serves {store.data_fingerprint}")
    value = predict_aadt(bundle, model_input(values, schema, bundle.features))
    if not math.isfinite(value):
        logger.error("model %s returned a non-finite prediction (%s)", schema.model_version, value)
        raise ApiError(ErrorCode.INTERNAL_ERROR, "the model returned a non-finite prediction")
    return PredictResponse(**envelope_fields(), data=PredictionResult(
        predicted_aadt=value, model_version=schema.model_version, reference_interval=None,
        out_of_domain=out_of_domain, warnings=warnings, disclaimer=DISCLAIMER))
